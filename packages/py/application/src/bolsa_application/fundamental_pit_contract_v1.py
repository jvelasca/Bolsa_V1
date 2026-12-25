"""Contrato versionado de análisis fundamental PIT — ``fundamental_pit_v1``.

Separa el bloque fundamental del análisis técnico (``analysis_engine_v2``), de
sus porcentajes y del canal de noticias (``NewsChannelV1``). Reutiliza los
módulos existentes de estados financieros PIT, tarjeta fundamental y scoring
determinista; no escribe BD, no envía órdenes y no activa AUTO/PAPER/LIVE.

Contrato temporal:

- Un estado solo entra si su cierre ``endDate`` es ≤ ``asOf`` **y** su
  disponibilidad real ``availableAt`` cae dentro del día ``asOf`` (corte fin de
  jornada UTC aplicado por ``bolsa_market.fundamentals_as_of``).
- Un pack ausente, legacy sin vintage o publicado después del corte no se
  retrofecha: se declara ``fa_pit_missing``.
- Cada campo financiero no disponible en el corte se declara hueco explícito
  en ``gaps``; nunca se rellena con el snapshot live de hoy.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from hashlib import sha256
from typing import Any

from bolsa_analytics.knowledge.fundamental_assessment import bias_from_fund_score
from bolsa_analytics.knowledge.fundamental_card import build_fundamental_card
from bolsa_market.fundamentals_as_of import (
    build_fundamentals_as_of_from_pack,
    filter_statement_rows,
    parse_statement_pack,
    statement_available_at,
    statement_end_date,
)

FUNDAMENTAL_PIT_CONTRACT_VERSION = "fundamental_pit_v1"
FUNDAMENTAL_PIT_SCHEMA_VERSION = "1.0.0"
FUNDAMENTAL_PIT_CHANNEL = "fundamental_pit"
NEWS_CHANNEL_VERSION = "NewsChannelV1"
TECHNICAL_ENGINE_VERSION = "analysis_engine_v2"

_HISTORY_KEYS = (
    "balanceSheetHistory",
    "incomeStatementHistory",
    "cashflowStatementHistory",
)

_REQUIRED_FINANCIAL_FIELDS: dict[str, tuple[str, ...]] = {
    "income": ("totalRevenue", "netIncome", "operatingIncome", "ebitda"),
    "balance": ("totalAssets", "totalStockholderEquity", "totalDebt", "totalCash"),
    "margins": ("operatingMargin", "profitMargin"),
    "growth": ("revenueGrowth", "earningsGrowth"),
    "debt": ("debtToEquity", "currentRatio"),
    "ratios": ("trailingPe", "forwardPe", "priceToBook", "roe", "roa", "fcfYield"),
    "cashflow": ("freeCashflow",),
}


def _numeric(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, Mapping):
        raw = value.get("raw")
        if isinstance(raw, bool) or not isinstance(raw, (int, float)):
            return None
        return float(raw)
    return None


def _first_metric(row: Mapping[str, Any] | None, *keys: str) -> float | None:
    if row is None:
        return None
    for key in keys:
        value = _numeric(row.get(key))
        if value is not None:
            return value
    return None


def _coalesce(*values: float | None) -> float | None:
    for value in values:
        if value is not None:
            return value
    return None


def _latest_rows(
    pack: Mapping[str, Any],
    as_of: str,
) -> dict[str, list[dict[str, Any]]]:
    return {
        history: filter_statement_rows(pack.get(history), as_of)
        for history in _HISTORY_KEYS
    }


def _publications(
    pack: Mapping[str, Any],
    filtered: Mapping[str, list[dict[str, Any]]],
) -> tuple[list[dict[str, Any]], int]:
    included: list[dict[str, Any]] = []
    included_ids: set[int] = set()
    for history in _HISTORY_KEYS:
        for row in filtered.get(history) or []:
            included_ids.add(id(row))
            included.append(
                {
                    "history": history,
                    "endDate": statement_end_date(row),
                    "availableAt": statement_available_at(row),
                    "availableAtSource": row.get("availableAtSource"),
                }
            )
    excluded = 0
    for history in _HISTORY_KEYS:
        raw_rows = pack.get(history)
        if not isinstance(raw_rows, list):
            continue
        excluded += sum(
            1
            for row in raw_rows
            if isinstance(row, dict) and id(row) not in included_ids
        )
    return included, excluded


def _financials(
    filtered: Mapping[str, list[dict[str, Any]]],
    rebuilt: Mapping[str, Any] | None,
) -> dict[str, dict[str, float | None]]:
    balance = filtered["balanceSheetHistory"][0] if filtered["balanceSheetHistory"] else None
    income = filtered["incomeStatementHistory"][0] if filtered["incomeStatementHistory"] else None
    snap = rebuilt or {}
    values: dict[str, float | None] = {
        "totalRevenue": _first_metric(income, "totalRevenue"),
        "netIncome": _first_metric(income, "netIncome"),
        "operatingIncome": _first_metric(income, "operatingIncome", "ebit"),
        "ebitda": _coalesce(
            _first_metric(income, "ebitda", "operatingIncome"),
            _numeric(snap.get("ebitda")),
        ),
        "totalAssets": _coalesce(
            _first_metric(balance, "totalAssets"),
            _numeric(snap.get("totalAssets")),
        ),
        "totalStockholderEquity": _first_metric(
            balance,
            "totalStockholderEquity",
            "commonStockEquity",
            "stockholdersEquity",
        ),
        "totalDebt": _coalesce(
            _first_metric(balance, "totalDebt", "longTermDebt"),
            _numeric(snap.get("totalDebt")),
        ),
        "totalCash": _coalesce(
            _first_metric(balance, "cash", "cashAndCashEquivalents"),
            _numeric(snap.get("totalCash")),
        ),
        "operatingMargin": _numeric(snap.get("operatingMargin")),
        "profitMargin": _numeric(snap.get("profitMargin")),
        "revenueGrowth": _numeric(snap.get("revenueGrowth")),
        "earningsGrowth": _numeric(snap.get("earningsGrowth")),
        "debtToEquity": _numeric(snap.get("debtToEquity")),
        "currentRatio": _numeric(snap.get("currentRatio")),
        "trailingPe": _numeric(snap.get("trailingPe")),
        "forwardPe": _numeric(snap.get("forwardPe")),
        "priceToBook": _numeric(snap.get("priceToBook")),
        "roe": _numeric(snap.get("roe")),
        "roa": _numeric(snap.get("roa")),
        "fcfYield": _numeric(snap.get("fcfYield")),
        "freeCashflow": _numeric(snap.get("freeCashflow")),
    }
    return {
        group: {field: values.get(field) for field in fields}
        for group, fields in _REQUIRED_FINANCIAL_FIELDS.items()
    }


def _gaps(
    rebuilt: Mapping[str, Any] | None,
    financials: Mapping[str, Mapping[str, Any]],
) -> list[dict[str, Any]]:
    if rebuilt is None:
        return [
            {
                "code": "fa_pit_missing",
                "group": "statements",
                "field": None,
                "reason": "no_statement_vintage_available_at_as_of",
            }
        ]
    gaps: list[dict[str, Any]] = []
    for group, fields in _REQUIRED_FINANCIAL_FIELDS.items():
        for field in fields:
            if financials[group].get(field) is None:
                gaps.append(
                    {
                        "code": "fa_pit_field_missing",
                        "group": group,
                        "field": field,
                        "reason": "not_available_at_as_of",
                    }
                )
    return gaps


def _contract_hash(payload: dict[str, Any]) -> str:
    canonical = json.dumps(
        {key: value for key, value in payload.items() if key != "contractHash"},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    return sha256(canonical.encode("utf-8")).hexdigest()


def build_fundamental_pit_contract(
    *,
    instrument_id: str,
    ticker: str,
    as_of: str,
    profile_snapshot: Mapping[str, Any] | None,
    close_price: float | None = None,
    regime: str | None = None,
) -> dict[str, Any]:
    """Construye el bloque determinista ``fundamental_pit_v1`` para un activo.

    ``profile_snapshot`` debe contener ``statementPack`` (``fa_statement_pack_v1``
    o ``v2`` con ``availableAt``). Un snapshot sin estados disponibles en el
    corte produce ``status="gap"`` y ``fa_pit_missing``, nunca un score live.
    ``regime`` es una etiqueta de contexto: v1 no cambia pesos ni umbrales por
    régimen.
    """
    day = str(as_of or "").strip()[:10]
    snapshot = dict(profile_snapshot) if profile_snapshot else None
    pack = parse_statement_pack(snapshot)
    rebuilt = (
        build_fundamentals_as_of_from_pack(pack, day, close_price=close_price)
        if pack is not None
        else None
    )
    filtered = _latest_rows(pack, day) if pack is not None else {
        history: [] for history in _HISTORY_KEYS
    }
    publications, excluded_count = (
        _publications(pack, filtered) if pack is not None else ([], 0)
    )
    financials = _financials(filtered, rebuilt)
    gaps = _gaps(rebuilt, financials)

    card: dict[str, Any] | None = None
    if rebuilt is not None:
        card = build_fundamental_card(
            instrument_id=instrument_id,
            ticker=ticker,
            fundamentals=rebuilt,
            as_of=day,
        )

    score_fund = card.get("scoreFund") if card else None
    score_display = card.get("scoreDisplay100") if card else None
    distress = bool(card.get("distress")) if card else False
    metadata = card.get("metadata") if card else {}
    metadata_dict = metadata if isinstance(metadata, dict) else {}
    score_version = metadata_dict.get("scoreVersion")
    bias = (
        bias_from_fund_score(float(score_fund))
        if isinstance(score_fund, (int, float))
        else "unknown"
    )
    regime_text = (
        str(regime).strip() if isinstance(regime, str) and regime.strip() else "unspecified"
    )
    if rebuilt is None:
        status = "gap"
    elif gaps:
        status = "partial"
    else:
        status = "available"

    payload: dict[str, Any] = {
        "contract": FUNDAMENTAL_PIT_CONTRACT_VERSION,
        "schemaVersion": FUNDAMENTAL_PIT_SCHEMA_VERSION,
        "channel": FUNDAMENTAL_PIT_CHANNEL,
        "instrument": {
            "id": instrument_id,
            "ticker": ticker,
            "sector": card.get("facts", {}).get("sector") if card else None,
        },
        "asOf": day,
        "regime": regime_text,
        "status": status,
        "usableForScoring": bool(
            card is not None
            and score_fund is not None
            and metadata_dict.get("pointInTime") != "blocked"
        ),
        "provenance": {
            "statementPackSchema": pack.get("schemaVersion") if pack else None,
            "capturedAt": pack.get("capturedAt") if pack else None,
            "sourceVersion": rebuilt.get("sourceVersion") if rebuilt else None,
            "statementAvailableAt": (
                rebuilt.get("statementAvailableAt") if rebuilt else None
            ),
            "pointInTime": metadata_dict.get("pointInTime"),
            "publications": publications,
            "excludedStatementRows": excluded_count,
        },
        "financials": financials,
        "gaps": gaps,
        "scoring": {
            "scoreVersion": score_version,
            "scoreFund": score_fund,
            "scoreDisplay100": score_display,
            "distress": distress,
            "pillars": card.get("pillars") if card else None,
            "coverage": metadata_dict.get("coverage"),
            "confidence": metadata_dict.get("confidence"),
        },
        "interpretation": {
            "scope": "per_asset",
            "basis": "deterministic_fund_score_v1",
            "bias": bias,
            "distress": distress,
            "regime": regime_text,
            "regimeApplied": False,
            "regimeNote": (
                "Etiqueta de contexto; fundamental_pit_v1 no altera pesos ni "
                "umbrales por régimen."
            ),
            "narrativeFacts": list(card.get("narrativeFacts") or []) if card else [],
            "warnings": list(card.get("warnings") or []) if card else [],
        },
        "separation": {
            "newsChannelVersion": NEWS_CHANNEL_VERSION,
            "technicalEngineVersion": TECHNICAL_ENGINE_VERSION,
            "independentOfNewsChannel": True,
            "independentOfTechnicalEngine": True,
            "separateFromTechnicalPercentages": True,
            "writesTechnicalAnalysis": False,
            "writesNewsChannel": False,
            "integratesAutomatically": False,
            "activationAllowed": False,
        },
    }
    payload["contractHash"] = _contract_hash(payload)
    return payload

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
from datetime import UTC, date, datetime, time, timedelta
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
FUNDAMENTAL_PIT_SCHEMA_VERSION = "1.1.0"
FUNDAMENTAL_PIT_CHANNEL = "fundamental_pit"
FUNDAMENTAL_PIT_CONSUMPTION_GUARD_VERSION = "fundamental_pit_consumption_guard_v1"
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

# Campos que el pack PIT puede no traer y que no impiden considerar el análisis
# suficientemente completo: múltiplos forward/book y crecimiento de beneficio no
# se derivan de estados históricos sin consenso de analistas.
_AUXILIARY_FINANCIAL_FIELDS: dict[str, tuple[str, ...]] = {
    "growth": ("earningsGrowth",),
    "ratios": ("forwardPe", "priceToBook"),
}

ESSENTIAL_FUNDAMENTAL_FIELDS: dict[str, tuple[str, ...]] = {
    group: tuple(
        field
        for field in fields
        if field not in _AUXILIARY_FINANCIAL_FIELDS.get(group, ())
    )
    for group, fields in _REQUIRED_FINANCIAL_FIELDS.items()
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


def _cutoff_instant(as_of: Any) -> datetime | None:
    text = str(as_of or "").strip()[:10]
    if not text:
        return None
    try:
        day = date.fromisoformat(text)
    except ValueError:
        return None
    return datetime.combine(day + timedelta(days=1), time.min, tzinfo=UTC)


def _parse_instant(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _build_completeness(
    *,
    status: str,
    financials: Mapping[str, Mapping[str, Any]],
    usable_for_scoring: bool,
    coverage: Any,
    confidence: Any,
) -> dict[str, Any]:
    essential_fields: list[str] = []
    essential_present: list[str] = []
    missing_essential: list[str] = []
    for group, fields in ESSENTIAL_FUNDAMENTAL_FIELDS.items():
        for field in fields:
            key = f"{group}.{field}"
            essential_fields.append(key)
            if financials.get(group, {}).get(field) is not None:
                essential_present.append(key)
            else:
                missing_essential.append(key)
    auxiliary_fields = [
        f"{group}.{field}"
        for group, fields in _AUXILIARY_FINANCIAL_FIELDS.items()
        for field in fields
        if financials.get(group, {}).get(field) is None
    ]
    if status == "gap":
        level = "gap"
    elif usable_for_scoring and not missing_essential:
        level = "complete"
    else:
        level = "partial"
    return {
        "level": level,
        "complete": level == "complete",
        "usableForScoring": usable_for_scoring,
        "scoringUsableDoesNotImplyComplete": True,
        "definition": (
            "complete exige score determinista utilizable y todos los campos "
            "esenciales presentes en el corte asOf; status=partial puede "
            "coexistir con level=complete cuando solo faltan campos auxiliares "
            "no esenciales. usableForScoring=true solo indica que el score pudo "
            "calcularse, no que el análisis fundamental esté completo."
        ),
        "essentialFields": essential_fields,
        "essentialPresent": essential_present,
        "missingEssentialFields": missing_essential,
        "auxiliaryFieldsMissing": auxiliary_fields,
        "coverage": coverage,
        "confidence": confidence,
    }


def evaluate_fundamental_pit_consumption(
    contract: Mapping[str, Any],
    *,
    require_complete: bool = True,
    min_coverage: float | None = None,
    allowed_confidence: tuple[str, ...] | set[str] | None = None,
    require_verified_provenance: bool = True,
) -> dict[str, Any]:
    """Guard determinista de consumo de ``fundamental_pit_v1``.

    No altera el contrato ni calcula scores: exige de forma explícita
    ``status``/``usableForScoring``, campos esenciales, ``coverage`` y
    ``confidence`` y procedencia verificable dentro del corte UTC de ``asOf``.
    En modo estricto (``require_complete=True``) un bloque parcial por campos
    esenciales o un ``gap`` quedan bloqueados; ``require_complete=False``
    declara el modo ``scoring_only`` de forma explícita y solo admite un score
    determinista utilizable.
    """
    checks: list[dict[str, Any]] = []

    def add_check(
        name: str,
        passed: bool,
        reason: str | None = None,
        *,
        required: bool = True,
    ) -> None:
        checks.append(
            {
                "name": name,
                "passed": bool(passed),
                "required": bool(required),
                "reason": reason,
            }
        )

    if not isinstance(contract, Mapping):
        add_check("contract_present", False, "contract_not_a_mapping")
        return {
            "guard": FUNDAMENTAL_PIT_CONSUMPTION_GUARD_VERSION,
            "mode": "complete" if require_complete else "scoring_only",
            "consumable": False,
            "checks": checks,
            "blockingReasons": ["contract_present: contract_not_a_mapping"],
        }

    is_contract = contract.get("contract") == FUNDAMENTAL_PIT_CONTRACT_VERSION
    add_check(
        "contract_version",
        is_contract,
        None if is_contract else "unexpected_contract_version",
    )

    status = contract.get("status")
    usable = contract.get("usableForScoring") is True
    status_ok = status in ("available", "partial") and usable
    add_check(
        "status_and_scoring",
        status_ok,
        None
        if status_ok
        else f"status={status!r} usableForScoring={contract.get('usableForScoring')!r}",
    )

    completeness = contract.get("completeness")
    completeness_map = completeness if isinstance(completeness, Mapping) else {}
    missing_essential = completeness_map.get("missingEssentialFields")
    missing_list = (
        list(missing_essential) if isinstance(missing_essential, list) else None
    )
    essential_ok = (
        completeness_map.get("level") == "complete"
        and completeness_map.get("complete") is True
        and missing_list == []
    )
    add_check(
        "essential_fields_complete",
        essential_ok,
        None
        if essential_ok
        else (
            "missing_essential_fields="
            + ",".join(str(item) for item in missing_list or ["unknown"])
        ),
        required=require_complete,
    )

    scoring = contract.get("scoring")
    scoring_map = scoring if isinstance(scoring, Mapping) else {}
    coverage = scoring_map.get("coverage")
    confidence = scoring_map.get("confidence")
    coverage_present = isinstance(coverage, (int, float)) and not isinstance(coverage, bool)
    coverage_ok = False
    if isinstance(coverage, (int, float)) and not isinstance(coverage, bool):
        coverage_ok = min_coverage is None or float(coverage) >= float(min_coverage)
    add_check(
        "coverage",
        coverage_ok,
        None
        if coverage_ok
        else (
            f"coverage={coverage!r} min_coverage={min_coverage!r}"
            if coverage_present
            else "coverage_missing"
        ),
    )
    confidence_ok = isinstance(confidence, str) and bool(confidence)
    if confidence_ok and allowed_confidence is not None:
        confidence_ok = confidence in set(allowed_confidence)
    add_check(
        "confidence",
        confidence_ok,
        None
        if confidence_ok
        else f"confidence={confidence!r} allowed={allowed_confidence!r}",
    )

    if require_verified_provenance:
        provenance = contract.get("provenance")
        provenance_map = provenance if isinstance(provenance, Mapping) else {}
        publications = provenance_map.get("publications")
        issues: list[str] = []
        as_of_text = str(contract.get("asOf") or "").strip()[:10]
        cutoff = _cutoff_instant(as_of_text)
        if cutoff is None:
            issues.append("asOf_invalid")
        if not isinstance(publications, list) or not publications:
            issues.append("publications_empty")
        else:
            for index, item in enumerate(publications):
                if not isinstance(item, Mapping):
                    issues.append(f"publication_{index}_invalid")
                    continue
                if item.get("history") not in _HISTORY_KEYS:
                    issues.append(f"publication_{index}_history_invalid")
                end_date = str(item.get("endDate") or "").strip()[:10]
                if not end_date:
                    issues.append(f"publication_{index}_endDate_missing")
                elif cutoff is not None and as_of_text and end_date > as_of_text:
                    issues.append(f"publication_{index}_endDate_after_asOf")
                if not str(item.get("availableAt") or "").strip():
                    issues.append(f"publication_{index}_availableAt_missing")
                else:
                    instant = _parse_instant(item.get("availableAt"))
                    if instant is None:
                        issues.append(f"publication_{index}_availableAt_invalid")
                    elif cutoff is not None and instant >= cutoff:
                        issues.append(f"publication_{index}_availableAt_after_cutoff")
                if not str(item.get("availableAtSource") or "").strip():
                    issues.append(f"publication_{index}_availableAtSource_missing")
        statement_available = provenance_map.get("statementAvailableAt")
        if not str(statement_available or "").strip():
            issues.append("statementAvailableAt_missing")
        else:
            instant = _parse_instant(statement_available)
            if instant is None:
                issues.append("statementAvailableAt_invalid")
            elif cutoff is not None and instant >= cutoff:
                issues.append("statementAvailableAt_after_cutoff")
        if provenance_map.get("pointInTime") == "blocked":
            issues.append("pointInTime_blocked")
        add_check(
            "provenance_verified",
            not issues,
            None if not issues else ";".join(issues),
        )

    blocking = [
        f"{check['name']}: {check['reason']}"
        for check in checks
        if check["required"] and not check["passed"]
    ]
    consumable = not blocking
    return {
        "guard": FUNDAMENTAL_PIT_CONSUMPTION_GUARD_VERSION,
        "mode": "complete" if require_complete else "scoring_only",
        "consumable": consumable,
        "checks": checks,
        "blockingReasons": blocking,
    }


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
    usable_for_scoring = bool(
        card is not None
        and score_fund is not None
        and metadata_dict.get("pointInTime") != "blocked"
    )
    scoring_coverage = metadata_dict.get("coverage")
    scoring_confidence = metadata_dict.get("confidence")
    scoring = {
        "scoreVersion": score_version,
        "scoreFund": score_fund,
        "scoreDisplay100": score_display,
        "distress": distress,
        "pillars": card.get("pillars") if card else None,
        "coverage": scoring_coverage,
        "confidence": scoring_confidence,
    }
    completeness = _build_completeness(
        status=status,
        financials=financials,
        usable_for_scoring=usable_for_scoring,
        coverage=scoring_coverage,
        confidence=scoring_confidence,
    )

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
        "usableForScoring": usable_for_scoring,
        "completeness": completeness,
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
        "scoring": scoring,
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

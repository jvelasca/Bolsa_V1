"""FA point-in-time desde estados financieros Yahoo (DÍA D).

Persiste un ``statementPack`` ligero en ``profile_snapshot`` al refresh.
Con ``asOf`` en el pasado: filtra estados con endDate ≤ D **y** disponibilidad
real ``availableAt`` dentro del día D (corte fin de jornada UTC: instante UTC
< 00:00 del día siguiente), deriva ratios desde balance/income/cashflow (sin TTM
live de financialData) e inyecta marketCap ≈ close×shares si hay precio as-of.

Cada revisión material de un estado se conserva como un vintage inmutable con su
propia ``availableAt`` (fecha de publicación del proveedor o captura real). Para
un D histórico se elige, por periodo, el último vintage disponible cuyo instante
UTC cae dentro del día D; el orden es cronológico (instantes UTC), nunca
lexicográfico sobre cadenas ISO. Nunca se sustituyen valores de un vintage
antiguo manteniendo su fecha.

Un estado sin vintage verificable no se usa: el hueco se declara como
``fa_pit_missing`` y nunca se retrofecha su captura.
"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, time, timedelta
from hashlib import sha256
from typing import Any

from bolsa_market.instrument_fundamentals import (
    FUNDAMENTALS_SOURCE_VERSION,
    build_fundamentals_snapshot,
    compute_fcf_yield,
)

STATEMENT_PACK_SCHEMA_VERSION = "fa_statement_pack_v2"
SUPPORTED_STATEMENT_PACK_SCHEMAS = frozenset(
    {"fa_statement_pack_v1", STATEMENT_PACK_SCHEMA_VERSION}
)
ASOF_SOURCE_VERSION = f"{FUNDAMENTALS_SOURCE_VERSION}_asof_statements_v3_pit_vintage"

_AVAILABILITY_KEYS = (
    "availableAt",
    "available_at",
    "publicationDate",
    "publishedAt",
    "filingDate",
    "filedDate",
    "acceptedDate",
)

_STATEMENT_SPECS: tuple[tuple[str, str, str], ...] = (
    ("balanceSheetHistory", "balanceSheetStatements", "balanceSheetStatements"),
    ("incomeStatementHistory", "incomeStatementHistory", "incomeStatementHistory"),
    ("cashflowStatementHistory", "cashflowStatements", "cashflowStatementHistory"),
)


def statement_end_date(row: dict[str, Any] | None) -> str | None:
    if not isinstance(row, dict):
        return None
    end = row.get("endDate")
    if isinstance(end, dict):
        fmt = end.get("fmt")
        if isinstance(fmt, str) and len(fmt) >= 10:
            return fmt[:10]
        raw = end.get("raw")
        if isinstance(raw, (int, float)):
            # Yahoo epoch seconds
            try:
                return datetime.fromtimestamp(float(raw), tz=UTC).date().isoformat()
            except (OverflowError, OSError, ValueError):
                return None
        if isinstance(raw, str) and len(raw) >= 10:
            return raw[:10]
    if isinstance(end, str) and len(end) >= 10:
        return end[:10]
    return None


def _iso_date_from_value(value: Any) -> str | None:
    if isinstance(value, dict):
        fmt = value.get("fmt")
        if isinstance(fmt, str) and len(fmt) >= 10:
            return fmt[:10]
        raw = value.get("raw")
        if isinstance(raw, (int, float)):
            try:
                return datetime.fromtimestamp(float(raw), tz=UTC).date().isoformat()
            except (OverflowError, OSError, ValueError):
                return None
        if isinstance(raw, str) and len(raw) >= 10:
            return raw[:10]
        return None
    if isinstance(value, str):
        text = value.strip()
        if len(text) >= 10:
            try:
                datetime.fromisoformat(text.replace("Z", "+00:00")[:10])
            except ValueError:
                return None
            return text[:10]
    return None


def _availability_from_value(value: Any) -> str | None:
    """Fecha/instante de disponibilidad preservando el timestamp si lo hay."""
    if isinstance(value, str):
        text = value.strip()
        if len(text) >= 10:
            try:
                datetime.fromisoformat(text.replace("Z", "+00:00"))
            except ValueError:
                pass
            else:
                return text
    return _iso_date_from_value(value)


def statement_available_at(row: dict[str, Any] | None) -> str | None:
    """Disponibilidad real del estado (fecha o instante ISO) o ``None``."""
    if not isinstance(row, dict):
        return None
    for key in _AVAILABILITY_KEYS:
        if key not in row:
            continue
        available = _availability_from_value(row.get(key))
        if available is not None:
            return available
    return None


def _availability_instant(value: str | None) -> datetime | None:
    """Normaliza una disponibilidad ISO a instante UTC comparable.

    Acepta fechas ``YYYY-MM-DD`` (medianoche UTC) e instantes ISO completos,
    con o sin zona horaria. Devuelve ``None`` si no es interpretable.
    """
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _capture_timestamp(captured_at: datetime | None) -> str:
    moment = captured_at or datetime.now(UTC)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    else:
        moment = moment.astimezone(UTC)
    return moment.replace(microsecond=0).isoformat()


def _stamp_rows(
    rows: list[Any],
    *,
    captured_at: datetime | None,
) -> list[dict[str, Any]]:
    captured_iso = _capture_timestamp(captured_at)
    stamped: list[dict[str, Any]] = []
    for raw in rows:
        if not isinstance(raw, dict):
            continue
        row = dict(raw)
        provider_day = None
        for key in _AVAILABILITY_KEYS:
            if key not in row:
                continue
            provider_day = _iso_date_from_value(row.get(key))
            if provider_day is not None:
                break
        if provider_day is not None:
            row["availableAt"] = provider_day
            row.setdefault("availableAtSource", "provider_publication")
        else:
            row["availableAt"] = captured_iso
            row["availableAtSource"] = "first_capture"
        stamped.append(row)
    return stamped


def _num(node: Any) -> float | None:
    if node is None:
        return None
    if isinstance(node, (int, float)):
        return float(node)
    if isinstance(node, dict):
        raw = node.get("raw")
        if isinstance(raw, (int, float)):
            return float(raw)
    return None


def _first(row: dict[str, Any] | None, *keys: str) -> float | None:
    if not isinstance(row, dict):
        return None
    for key in keys:
        if key in row:
            val = _num(row.get(key))
            if val is not None:
                return val
    return None


def _row_material_fingerprint(row: dict[str, Any]) -> str:
    """Huella determinista del contenido material de un estado (sin metadatos PIT)."""
    ignored = set(_AVAILABILITY_KEYS) | {"availableAt", "availableAtSource"}
    material = {key: value for key, value in row.items() if key not in ignored}
    canonical = json.dumps(
        material,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )
    return sha256(canonical.encode("utf-8")).hexdigest()


def _as_of_cutoff(as_of: str | None) -> datetime | None:
    """Instante UTC exclusivo de cierre del día D (00:00 del día siguiente)."""
    text = str(as_of or "").strip()[:10]
    if not text:
        return None
    try:
        day = date.fromisoformat(text)
    except ValueError:
        return None
    return datetime.combine(day + timedelta(days=1), time.min, tzinfo=UTC)


def filter_statement_rows(
    rows: list[Any] | None,
    as_of: str,
) -> list[dict[str, Any]]:
    """Estados disponibles en D: último vintage por periodo; cierres más recientes primero.

    Contrato temporal: D es un día de calendario con **corte fin de jornada UTC**
    (se admite todo ``availableAt`` cuyo instante UTC sea anterior a las 00:00
    UTC del día siguiente a D). Un estado sin ``availableAt`` verificable se
    excluye (fail-closed): la fecha de cierre del periodo no demuestra cuándo
    estuvo disponible. Si un mismo periodo tiene varias revisiones, solo se usa
    la última cuyo instante UTC caiga dentro del día D comparando instantes UTC
    (nunca cadenas ISO con offsets distintos); ante instantes idénticos gana la
    última fila del pack (desempate determinista). Las versiones anteriores
    quedan en el pack para otros D históricos.
    """
    cut = str(as_of or "").strip()[:10]
    cutoff = _as_of_cutoff(cut)
    if cutoff is None:
        return []
    latest_by_end: dict[str, tuple[tuple[datetime, int], dict[str, Any]]] = {}
    for index, row in enumerate(rows or []):
        if not isinstance(row, dict):
            continue
        end = statement_end_date(row)
        if end is None or end > cut:
            continue
        available = statement_available_at(row)
        if available is None:
            continue
        available_instant = _availability_instant(available)
        if available_instant is None or available_instant >= cutoff:
            continue
        rank = (available_instant, index)
        current = latest_by_end.get(end)
        if current is None or rank >= current[0]:
            latest_by_end[end] = (rank, row)
    kept = [entry[1] for entry in latest_by_end.values()]
    kept.sort(key=lambda r: statement_end_date(r) or "", reverse=True)
    return kept


def extract_statement_pack(
    yahoo_modules: dict[str, Any],
    *,
    captured_at: datetime | None = None,
) -> dict[str, Any]:
    """Compact pack to persist (histories + sector) sellando disponibilidad real.

    Si el proveedor expone fecha de publicación/filing se conserva; si no, la
    fila recibe el instante real de esta primera captura (nunca una fecha
    histórica sintética).
    """
    profile = yahoo_modules.get("summaryProfile") or {}
    sector = profile.get("sector") if isinstance(profile, dict) else None
    captured_iso = _capture_timestamp(captured_at)
    pack: dict[str, Any] = {
        "schemaVersion": STATEMENT_PACK_SCHEMA_VERSION,
        "capturedAt": captured_iso,
        "sector": sector.strip() if isinstance(sector, str) and sector.strip() else None,
    }
    for hist_key, primary_list, alt_list in _STATEMENT_SPECS:
        mod = yahoo_modules.get(hist_key)
        rows: list[Any] = []
        if isinstance(mod, dict):
            raw = mod.get(primary_list)
            if not isinstance(raw, list) or not raw:
                raw = mod.get(alt_list)
            if isinstance(raw, list):
                rows = [r for r in raw if isinstance(r, dict)]
        pack[hist_key] = _stamp_rows(rows, captured_at=captured_at)
    return pack


def _vintage_available_at(
    row: dict[str, Any],
    *,
    fallback_capture: Any,
) -> tuple[str | None, str]:
    """Disponibilidad propia de la fila entrante; nunca la hereda de otro vintage."""
    # Una fila ya sellada por ``extract_statement_pack`` conserva su propia fecha
    # (no se reduce a día ni se sustituye por la de otro vintage).
    for key in ("availableAt", "available_at"):
        if key in row:
            stamped = _availability_from_value(row.get(key))
            if stamped is not None:
                source = str(row.get("availableAtSource") or "").strip()
                if not source:
                    source = (
                        "provider_publication"
                        if any(
                            k not in ("availableAt", "available_at", "availableAtSource")
                            and k in row
                            for k in _AVAILABILITY_KEYS
                        )
                        else "first_capture"
                    )
                return stamped, source
    provider_day = None
    for key in _AVAILABILITY_KEYS:
        if key in ("availableAt", "available_at") or key not in row:
            continue
        provider_day = _iso_date_from_value(row.get(key))
        if provider_day is not None:
            break
    if provider_day is not None:
        return provider_day, "provider_publication"
    if isinstance(fallback_capture, str) and fallback_capture.strip():
        return fallback_capture.strip(), "first_capture"
    return None, "first_capture"


def merge_statement_packs(
    previous: dict[str, Any] | None,
    current: dict[str, Any] | None,
) -> dict[str, Any] | None:
    """Fusiona packs conservando vintages inmutables (sin backdating).

    Las filas ya vistas se conservan intactas. Si la captura actual repite el
    mismo contenido material de un periodo y ya existe un vintage con
    disponibilidad verificable igual o anterior a la entrante, no se crea
    vintage nuevo. Si el contenido cambia, si la fila anterior carece de
    disponibilidad verificable (legacy v1), o si la entrante acredita una
    disponibilidad anterior a la existente, se añade una fila nueva con su
    propia disponibilidad (publicación del proveedor o captura real de este
    pack); nunca se sobrescriben los valores de un vintage antiguo manteniendo
    su fecha.
    """
    if not isinstance(current, dict):
        return dict(previous) if isinstance(previous, dict) else None
    if not isinstance(previous, dict):
        return dict(current)
    merged: dict[str, Any] = dict(current)
    merged["schemaVersion"] = STATEMENT_PACK_SCHEMA_VERSION
    fallback_capture = current.get("capturedAt")
    for hist_key, _primary, _alt in _STATEMENT_SPECS:
        prev_rows = previous.get(hist_key)
        curr_rows = current.get(hist_key)
        merged_rows: list[dict[str, Any]] = []
        for raw in prev_rows if isinstance(prev_rows, list) else []:
            if not isinstance(raw, dict):
                continue
            if statement_end_date(raw) is None:
                continue
            merged_rows.append(dict(raw))
        for raw in curr_rows if isinstance(curr_rows, list) else []:
            if not isinstance(raw, dict):
                continue
            end = statement_end_date(raw)
            if end is None:
                continue
            incoming = dict(raw)
            available_at, available_source = _vintage_available_at(
                incoming,
                fallback_capture=fallback_capture,
            )
            if available_at is None:
                continue
            incoming["availableAt"] = available_at
            incoming["availableAtSource"] = available_source
            fingerprint = _row_material_fingerprint(incoming)
            incoming_available = _availability_instant(available_at)
            duplicate = False
            if incoming_available is not None:
                for existing in merged_rows:
                    if statement_end_date(existing) != end:
                        continue
                    if _row_material_fingerprint(existing) != fingerprint:
                        continue
                    existing_available = statement_available_at(existing)
                    existing_instant = _availability_instant(existing_available)
                    if (
                        existing_instant is not None
                        and existing_instant <= incoming_available
                    ):
                        duplicate = True
                        break
            if duplicate:
                continue
            merged_rows.append(incoming)

        if merged_rows:
            merged[hist_key] = merged_rows
        elif isinstance(curr_rows, list):
            merged[hist_key] = []
        elif isinstance(prev_rows, list):
            merged[hist_key] = list(prev_rows)
    return merged


def parse_statement_pack(snapshot: dict[str, Any] | None) -> dict[str, Any] | None:
    if not isinstance(snapshot, dict):
        return None
    pack = snapshot.get("statementPack")
    if not isinstance(pack, dict):
        return None
    if pack.get("schemaVersion") not in SUPPORTED_STATEMENT_PACK_SCHEMAS:
        return None
    return pack


def _modules_from_pack(
    pack: dict[str, Any],
    as_of: str,
    *,
    close_price: float | None,
) -> dict[str, Any]:
    sector = pack.get("sector")
    modules: dict[str, Any] = {
        "summaryProfile": {"sector": sector} if sector else {},
        "summaryDetail": {},
        "financialData": {},
        "defaultKeyStatistics": {},
    }

    bals = filter_statement_rows(pack.get("balanceSheetHistory"), as_of)
    incs = filter_statement_rows(pack.get("incomeStatementHistory"), as_of)
    cfs = filter_statement_rows(pack.get("cashflowStatementHistory"), as_of)

    modules["balanceSheetHistory"] = {"balanceSheetStatements": bals}
    modules["incomeStatementHistory"] = {"incomeStatementHistory": incs}
    modules["cashflowStatementHistory"] = {"cashflowStatements": cfs}

    bal = bals[0] if bals else None
    inc = incs[0] if incs else None
    inc_prev = incs[1] if len(incs) > 1 else None
    cf = cfs[0] if cfs else None

    shares = _first(
        bal,
        "ordinarySharesNumber",
        "commonStock",
        "shareIssued",
    )
    total_debt = _first(bal, "totalDebt", "longTermDebt")
    total_cash = _first(bal, "cash", "cashAndCashEquivalents")
    equity = _first(bal, "totalStockholderEquity", "commonStockEquity", "stockholdersEquity")
    tca = _first(bal, "totalCurrentAssets")
    tcl = _first(bal, "totalCurrentLiabilities")
    revenue = _first(inc, "totalRevenue")
    op_inc = _first(inc, "operatingIncome", "ebit")
    net_income = _first(inc, "netIncome")
    revenue_prev = _first(inc_prev, "totalRevenue")
    ebitda = _first(inc, "ebitda", "operatingIncome")

    cfo = _first(
        cf,
        "totalCashFromOperatingActivities",
        "operatingCashflow",
        "cashFlowFromContinuingOperatingActivities",
    )
    capex = _first(cf, "capitalExpenditures", "purchaseOfPPE")
    fcf = None
    if cfo is not None:
        # Capex Yahoo often negative; FCF = CFO + capex (if capex signed) or CFO - |capex|
        if capex is None:
            fcf = cfo
        elif capex <= 0:
            fcf = cfo + capex
        else:
            fcf = cfo - capex

    financial: dict[str, Any] = {}
    if total_debt is not None:
        financial["totalDebt"] = {"raw": total_debt}
    if total_cash is not None:
        financial["totalCash"] = {"raw": total_cash}
    if tca is not None and tcl is not None and tcl > 0:
        financial["currentRatio"] = {"raw": tca / tcl}
    if total_debt is not None and equity is not None and equity > 0:
        financial["debtToEquity"] = {"raw": total_debt / equity}
    if op_inc is not None and revenue is not None and revenue > 0:
        financial["operatingMargins"] = {"raw": op_inc / revenue}
    if net_income is not None and revenue is not None and revenue > 0:
        financial["profitMargins"] = {"raw": net_income / revenue}
    if net_income is not None and equity is not None and equity > 0:
        financial["returnOnEquity"] = {"raw": net_income / equity}
    ta = _first(bal, "totalAssets")
    if net_income is not None and ta is not None and ta > 0:
        financial["returnOnAssets"] = {"raw": net_income / ta}
    if revenue is not None and revenue_prev is not None and revenue_prev > 0:
        financial["revenueGrowth"] = {"raw": (revenue - revenue_prev) / abs(revenue_prev)}
    if ebitda is not None:
        financial["ebitda"] = {"raw": ebitda}
    if fcf is not None:
        financial["freeCashflow"] = {"raw": fcf}
    if close_price is not None and close_price > 0:
        financial["currentPrice"] = {"raw": close_price}

    modules["financialData"] = financial

    detail: dict[str, Any] = {}
    if close_price is not None and shares is not None and shares > 0:
        mcap = close_price * shares
        detail["marketCap"] = {"raw": mcap}
        if net_income is not None and shares > 0:
            eps = net_income / shares
            modules["defaultKeyStatistics"] = {
                "trailingEps": {"raw": eps},
                "bookValue": (
                    {"raw": equity / shares} if equity is not None and shares > 0 else None
                ),
                "sharesOutstanding": {"raw": shares},
            }
            # drop None bookValue
            dks = {k: v for k, v in modules["defaultKeyStatistics"].items() if v is not None}
            modules["defaultKeyStatistics"] = dks
            if eps > 0:
                detail["trailingPE"] = {"raw": close_price / eps}
    elif shares is not None:
        modules["defaultKeyStatistics"] = {"sharesOutstanding": {"raw": shares}}

    modules["summaryDetail"] = detail
    return modules


def build_fundamentals_as_of_from_pack(
    pack: dict[str, Any] | None,
    as_of: str,
    *,
    close_price: float | None = None,
) -> dict[str, Any] | None:
    """Rebuild fundamentals snapshot usable as-of D. None if insufficient statements.

    D es un día con corte fin de jornada UTC (ver :func:`filter_statement_rows`).
    """
    if not isinstance(pack, dict):
        return None
    cut = str(as_of or "").strip()[:10]
    bals = filter_statement_rows(pack.get("balanceSheetHistory"), cut)
    incs = filter_statement_rows(pack.get("incomeStatementHistory"), cut)
    if not bals and not incs:
        return None

    modules = _modules_from_pack(pack, cut, close_price=close_price)
    snap = build_fundamentals_snapshot(yahoo_modules=modules)
    # Procedencia real: nunca se sintetiza una captura histórica en D.
    captured_at = pack.get("capturedAt")
    if isinstance(captured_at, str) and captured_at.strip():
        snap["capturedAt"] = captured_at.strip()
        snap["fetchedAt"] = captured_at.strip()
    else:
        snap.pop("fetchedAt", None)
    used_rows = [
        *bals,
        *incs,
        *filter_statement_rows(pack.get("cashflowStatementHistory"), cut),
    ]
    available_rows = [
        (instant, available)
        for row in used_rows
        if (available := statement_available_at(row)) is not None
        and (instant := _availability_instant(available)) is not None
    ]
    snap["statementAvailableAt"] = (
        max(available_rows, key=lambda pair: pair[0])[1] if available_rows else None
    )
    snap["sourceVersion"] = ASOF_SOURCE_VERSION
    snap["asOfDate"] = cut
    snap["asOfReconstructed"] = True
    # Ensure fcfYield if mcap+fcf present
    if snap.get("fcfYield") is None:
        snap["fcfYield"] = compute_fcf_yield(
            free_cashflow=snap.get("freeCashflow"),
            market_cap=snap.get("marketCap"),
        )
    return snap


RECONSTRUCTED_WARNING = (
    "FA as-of: reconstruida desde estados financieros con cierre ≤ DÍA D y "
    "disponibilidad real ≤ DÍA D (sin TTM live Yahoo; marketCap vía "
    "precio×acciones si hay barra)."
)

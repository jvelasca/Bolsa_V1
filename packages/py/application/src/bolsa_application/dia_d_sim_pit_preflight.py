"""Compuerta de cobertura PIT previa al E2E del Sim Walk.

Cubre sector PIT, liquidez/ADV, divisa, FA PIT (``fa_statement_pack_v2`` con
``availableAt`` oficial) y la fecha mínima certificable para lanzar el viaje.

El informe es verificable por instrumento y reutiliza la misma resolución
canónica de IDs que el worker y ``compute_ohlcv_liquidity_context``. Cualquier
hueco bloqueante (sin observación de sector <= t0, sin procedencia, menos de 20
sesiones válidas, divisa desconocida, FA PIT ausente/no disponible en t0 o
universo con divisas mixtas) hace que ``ok`` sea ``False``. Nunca rellena
huecos ni usa valores por defecto.

``gaps`` conserva el contrato histórico (lista de códigos bloqueantes). Se
añaden ``blockingGaps``, ``warnings``, ``gapMessages`` y, por instrumento,
estado FA y ``earliestCertifiableDate``.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from bolsa_application.dia_d_sim_runs import (
    compute_ohlcv_liquidity_context,
    normalize_currency_code,
)

__all__ = [
    "FUNNEL_WARMUP_SESSIONS",
    "GAP_MESSAGES",
    "MIN_LIQUIDITY_SESSIONS",
    "PitPreflightInstrument",
    "build_pit_preflight_report",
    "empty_preflight_report",
    "gap_message",
    "summarize_fa_pit",
]

PREFLIGHT_SCHEMA_VERSION = "dia-d-sim-pit-preflight-v1"
FUNNEL_WARMUP_SESSIONS = 60
MIN_LIQUIDITY_SESSIONS = 20
OFFICIAL_FA_AVAILABLE_SOURCES = frozenset(
    {
        "cnmv_ifa_official_publication",
        "afm_esef_nl_official_publication",
    }
)

GAP_MESSAGES: dict[str, str] = {
    "universe_empty": "Sin dato todavía: el universo consultado está vacío.",
    "t0_invalid": "La fecha DÍA-D solicitada no es válida.",
    "t0_before_earliest_certifiable": (
        "El DÍA-D solicitado es anterior a la fecha mínima certificable."
    ),
    "sector_missing": (
        "Sin dato todavía: falta observación sectorial PIT con fecha ≤ DÍA-D."
    ),
    "sector_after_t0": (
        "La observación sectorial disponible es posterior al DÍA-D solicitado."
    ),
    "sector_as_of_invalid": "La fecha de la observación sectorial no es válida.",
    "sector_provenance_missing": (
        "La observación sectorial no declara fuente y referencia verificables."
    ),
    "liquidity_missing": (
        "Sin liquidez calculable: faltan al menos 20 sesiones válidas ≤ DÍA-D "
        "con precio y volumen."
    ),
    "currency_unknown": "Divisa del instrumento desconocida.",
    "contract_currency_unknown": "Divisa del instrumento desconocida.",
    "currency_mixed": "El universo mezcla divisas y no es simulable en un solo run.",
    "fa_pit_missing": (
        "Sin dato todavía: falta FA PIT v2 con availableAt oficial ≤ DÍA-D."
    ),
    "fa_distress": (
        "FA en distress: el filtro fundamental vetoja compras nuevas (aviso)."
    ),
    "source_not_available_for_market": (
        "Sin dato todavía: fuente PIT oficial de sector no incorporada para este "
        "mercado."
    ),
    "fa_source_not_available_for_market": (
        "Sin dato todavía: fuente FA PIT oficial no incorporada para este mercado."
    ),
    "pit_sector_missing_as_of_fallback": (
        "Fallback sectorial declarado: se usa la última observación disponible y "
        "su fecha real es posterior al DÍA-D."
    ),
    "estudio_list_missing": (
        "Sin dato todavía: la lista ESTUDIO no existe en el catálogo."
    ),
    "estudio_list_empty": "Sin dato todavía: la lista ESTUDIO está vacía.",
    "pit_instrument_missing": (
        "Sin dato todavía: el instrumento no existe en el catálogo canónico."
    ),
    "instrument_missing": (
        "Sin dato todavía: el instrumento no existe en el catálogo canónico."
    ),
}


def gap_message(gap: str) -> str:
    """Mensaje legible en español para un código de hueco del preflight."""
    text = str(gap or "").strip()
    if text.startswith("currency_mixed:"):
        return (
            "El universo mezcla divisas ("
            + text.split(":", 1)[1]
            + ") y no es simulable en un solo run."
        )
    if text in GAP_MESSAGES:
        return GAP_MESSAGES[text]
    if text.startswith("pit_instrument_missing"):
        return GAP_MESSAGES["pit_instrument_missing"]
    return text


@dataclass(frozen=True, slots=True)
class PitPreflightInstrument:
    key: str
    instrument_id: str
    symbol: str
    currency: str | None
    exchange: str | None = None


def _field(row: Mapping[str, Any], *keys: str) -> Any:
    for key in keys:
        if key in row and row[key] is not None:
            return row[key]
    return None


def _bar_day(bar: Any) -> str:
    raw = (
        bar.get("timestamp")
        if isinstance(bar, Mapping)
        else getattr(bar, "timestamp", None)
    )
    return str(raw or "").strip()[:10]


def _bar_close_volume(bar: Any) -> tuple[Any, Any]:
    if isinstance(bar, Mapping):
        return bar.get("close"), bar.get("volume")
    return getattr(bar, "close", None), getattr(bar, "volume", None)


def _finite_positive(raw: Any) -> float | None:
    if raw is None or isinstance(raw, bool):
        return None
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return None
    if value != value or value <= 0:
        return None
    if value in (float("inf"), float("-inf")):
        return None
    return value


def _parse_day(raw: Any) -> date | None:
    if isinstance(raw, datetime):
        return raw.date()
    if isinstance(raw, date):
        return raw
    text = str(raw or "").strip()[:10]
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def _instant_text_to_day(raw: Any) -> str | None:
    """Día de calendario UTC en el que una disponibilidad es utilizable."""
    if raw is None:
        return None
    if isinstance(raw, datetime):
        moment = raw
    elif isinstance(raw, date):
        return raw.isoformat()
    else:
        text = str(raw).strip()
        if not text:
            return None
        candidate = text[:-1] + "+00:00" if text.endswith("Z") else text
        try:
            moment = datetime.fromisoformat(candidate)
        except ValueError:
            day = _parse_day(text)
            return day.isoformat() if day is not None else None
    return moment.date().isoformat()


def _availability_day(row: Mapping[str, Any]) -> str | None:
    from bolsa_market.fundamentals_as_of import (  # noqa: PLC0415
        statement_available_at,
    )

    available = statement_available_at(dict(row))
    if available is None:
        return None
    return _instant_text_to_day(available)


def summarize_fa_pit(
    profile_snapshot: Mapping[str, Any] | None,
    *,
    t0: str,
    instrument_id: str = "",
    ticker: str = "",
    close_price: float | None = None,
) -> dict[str, Any]:
    """Resume el estado FA PIT de un ``profile_snapshot`` en ``t0`` (fail-closed).

    - ``schemaVersion`` distingue ``fa_statement_pack_v2`` de legacy v1.
    - ``firstAvailableAt`` es el primer día en que las tres historias tienen al
      menos una fila con ``availableAt`` verificable (nunca se infiere de la
      fecha de cierre).
    - ``status``: ``ok`` | ``distress`` | ``missing`` | ``v1_untimed`` | ``no_pack``.
    - ``pitReady`` solo es ``True`` con pack v2 y FA reconstruible en ``t0``.
    """
    t0_day = str(t0 or "").strip()[:10]
    snapshot = dict(profile_snapshot) if isinstance(profile_snapshot, Mapping) else {}
    pack_raw = snapshot.get("statementPack")
    pack = pack_raw if isinstance(pack_raw, Mapping) else None
    schema = str(pack.get("schemaVersion") or "").strip() if pack else ""

    histories = (
        "balanceSheetHistory",
        "incomeStatementHistory",
        "cashflowStatementHistory",
    )
    total_rows = 0
    rows_with_available_at = 0
    available_at_sources: set[str] = set()
    official_available_rows = 0
    first_available_days: list[str | None] = []
    for hist in histories:
        raw_rows = pack.get(hist) if isinstance(pack, Mapping) else None
        hist_days: list[str] = []
        if isinstance(raw_rows, Sequence) and not isinstance(
            raw_rows, (str, bytes)
        ):
            for row in raw_rows:
                if not isinstance(row, Mapping):
                    continue
                total_rows += 1
                source = str(row.get("availableAtSource") or "").strip()
                if source:
                    available_at_sources.add(source)
                day = _availability_day(row)
                if day is None:
                    continue
                rows_with_available_at += 1
                if source in OFFICIAL_FA_AVAILABLE_SOURCES:
                    official_available_rows += 1
                hist_days.append(day)
        first_available_days.append(min(hist_days) if hist_days else None)

    first_available_at = (
        max(day for day in first_available_days if day is not None)
        if first_available_days
        and all(day is not None for day in first_available_days)
        else None
    )

    status = "no_pack"
    reason = "fa_pit_missing"
    pit_ready = False
    statement_available_at: str | None = None
    distress = False

    if pack is not None:
        if schema != "fa_statement_pack_v2" and rows_with_available_at == 0:
            status = "v1_untimed"
        from bolsa_application.dia_d_study_fa import evaluate_fa_as_of  # noqa: PLC0415

        decision = evaluate_fa_as_of(
            instrument_id=instrument_id,
            ticker=ticker,
            as_of=t0_day,
            profile_snapshot=snapshot,
            close_price=close_price,
        )
        if decision.missing:
            status = "v1_untimed" if status == "v1_untimed" else "missing"
            reason = "fa_pit_missing"
        elif decision.distress:
            status = "distress"
            reason = "fa_distress"
            distress = True
            # FA PIT utilizable pero con veto de compras; no bloquea el run.
            pit_ready = schema == "fa_statement_pack_v2"
        else:
            status = "ok"
            reason = "fa_ok"
            pit_ready = schema == "fa_statement_pack_v2"
        if decision.card is not None:
            raw_available = decision.card.get("statementAvailableAt")
            if raw_available is not None:
                statement_available_at = _instant_text_to_day(raw_available)

    pack_captured_at: str | None = None
    if isinstance(pack, Mapping):
        raw_captured = pack.get("capturedAt")
        if raw_captured is not None:
            captured_text = str(raw_captured).strip()
            if captured_text:
                pack_captured_at = captured_text

    return {
        "schemaVersion": schema or None,
        "status": status,
        "reason": reason,
        "pitReady": pit_ready,
        "distress": distress,
        "firstAvailableAt": first_available_at,
        "statementAvailableAt": statement_available_at,
        "rowsTotal": total_rows,
        "rowsWithAvailableAt": rows_with_available_at,
        "availableAtSources": sorted(available_at_sources),
        "officialAvailableAtRows": official_available_rows,
        "capturedAt": pack_captured_at,
    }


def _valid_sessions_and_bars(
    bars: Sequence[Any],
    *,
    t0: date,
) -> tuple[int, int]:
    days: set[str] = set()
    available = 0
    for bar in bars:
        day_text = _bar_day(bar)
        try:
            day_value = date.fromisoformat(day_text)
        except ValueError:
            continue
        if day_value > t0:
            continue
        available += 1
        close, volume = _bar_close_volume(bar)
        if _finite_positive(close) is None or _finite_positive(volume) is None:
            continue
        days.add(day_text)
    return available, len(days)


def _valid_session_days(bars: Sequence[Any]) -> list[str]:
    days: set[str] = set()
    for bar in bars:
        day_text = _bar_day(bar)
        try:
            date.fromisoformat(day_text)
        except ValueError:
            continue
        close, volume = _bar_close_volume(bar)
        if _finite_positive(close) is None or _finite_positive(volume) is None:
            continue
        days.add(day_text)
    return sorted(days)


def _nth_day(days: Sequence[str], index: int) -> str | None:
    if len(days) > index:
        return days[index]
    return None


def _messages_for(codes: Sequence[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for code in codes:
        text = gap_message(code)
        if text and text not in seen:
            seen.add(text)
            out.append(text)
    return out


def build_pit_preflight_report(
    *,
    t0: str,
    instruments: Sequence[PitPreflightInstrument],
    observations: Mapping[str, Mapping[str, Any]],
    bars_by_symbol: Mapping[str, Sequence[Any]],
    fa_by_instrument: Mapping[str, Mapping[str, Any]] | None = None,
    allow_sector_as_of_fallback: bool = False,
) -> dict[str, Any]:
    """Informe de cobertura PIT; nunca rellena huecos ni usa valores por defecto.

    ``fa_by_instrument`` es opcional para compatibilidad con llamadas legacy y
    la auditoría Gate 0; cuando se aporta, cada instrumento debe tener estado
    FA (o se declara ``fa_pit_missing``). ``bars_by_symbol`` puede contener la
    historia completa: la liquidez se evalúa en ``t0`` y la fecha mínima
    certificable usa los primeros 60 días válidos.
    """
    global_gaps: list[str] = []
    global_warnings: list[str] = []
    t0_text = str(t0 or "").strip()[:10]
    try:
        t0_date: date | None = date.fromisoformat(t0_text)
    except ValueError:
        t0_date = None
        global_gaps.append("t0_invalid")
    if not instruments:
        global_gaps.append("universe_empty")
    fa_required = fa_by_instrument is not None
    fa_map: Mapping[str, Mapping[str, Any]] = fa_by_instrument or {}

    rows: list[dict[str, Any]] = []
    known_currencies: set[str] = set()
    ordered = sorted(instruments, key=lambda item: item.key)
    for instrument in ordered:
        gaps: list[str] = []
        warnings: list[str] = []
        key = str(instrument.key or "").strip().upper()
        instrument_id = str(instrument.instrument_id or "").strip()
        exchange = str(instrument.exchange or "").strip().upper() or None
        currency = normalize_currency_code(instrument.currency)
        if currency is None:
            gaps.append("currency_unknown")
        else:
            known_currencies.add(currency)

        observation = observations.get(instrument_id)
        if observation is None:
            observation = observations.get(key)
        sector = ""
        sector_as_of = ""
        sector_source = ""
        sector_reference = ""
        sector_version = ""
        sector_retrieved_at = ""
        sector_day: str | None = None
        if not isinstance(observation, Mapping):
            gaps.append("sector_missing")
            if exchange and exchange != "BME":
                gaps.append("source_not_available_for_market")
        else:
            sector = str(_field(observation, "sector") or "").strip()
            sector_as_of = str(
                _field(observation, "asOf", "as_of") or ""
            ).strip()[:10]
            sector_source = str(_field(observation, "source") or "").strip()
            sector_reference = str(
                _field(observation, "sourceReference", "source_reference") or ""
            ).strip()
            sector_version = str(
                _field(observation, "sourceVersion", "source_version") or ""
            ).strip()
            sector_retrieved_at = str(
                _field(observation, "retrievedAt", "retrieved_at") or ""
            ).strip()
            if not sector:
                gaps.append("sector_missing")
                if exchange and exchange != "BME":
                    gaps.append("source_not_available_for_market")
            obs_date = _parse_day(sector_as_of)
            if obs_date is not None:
                sector_day = obs_date.isoformat()
            if obs_date is None:
                gaps.append("sector_as_of_invalid")
            elif t0_date is not None and obs_date > t0_date:
                if allow_sector_as_of_fallback:
                    warnings.append("pit_sector_missing_as_of_fallback")
                else:
                    gaps.append("sector_after_t0")
            if not sector_source or not sector_reference:
                gaps.append("sector_provenance_missing")
            if not sector_version:
                gaps.append("sector_provenance_missing")

        bars = bars_by_symbol.get(key) or bars_by_symbol.get(instrument_id) or []
        if t0_date is not None:
            bars_available, valid_sessions = _valid_sessions_and_bars(
                bars, t0=t0_date
            )
        else:
            bars_available, valid_sessions = 0, 0
        liquidity: dict[str, Any] | None = None
        if currency is not None and t0_date is not None:
            liquidity = compute_ohlcv_liquidity_context(
                bars,
                as_of=t0_text,
                currency=currency,
            )
        if liquidity is None and "currency_unknown" not in gaps:
            gaps.append("liquidity_missing")

        # FA PIT (opcional para llamadas legacy/auditoría).
        fa_summary: dict[str, Any] | None = None
        if fa_required:
            raw_fa = fa_map.get(instrument_id)
            if raw_fa is None:
                raw_fa = fa_map.get(key)
            if isinstance(raw_fa, Mapping):
                fa_summary = {
                    "schemaVersion": raw_fa.get("schemaVersion"),
                    "status": str(raw_fa.get("status") or "missing"),
                    "reason": str(raw_fa.get("reason") or "fa_pit_missing"),
                    "pitReady": bool(raw_fa.get("pitReady")),
                    "distress": bool(raw_fa.get("distress")),
                    "firstAvailableAt": (
                        str(raw_fa.get("firstAvailableAt"))[:10]
                        if raw_fa.get("firstAvailableAt")
                        else None
                    ),
                    "statementAvailableAt": (
                        str(raw_fa.get("statementAvailableAt"))[:10]
                        if raw_fa.get("statementAvailableAt")
                        else None
                    ),
                    "rowsTotal": int(raw_fa.get("rowsTotal") or 0),
                    "rowsWithAvailableAt": int(
                        raw_fa.get("rowsWithAvailableAt") or 0
                    ),
                    "availableAtSources": [
                        str(source).strip()
                        for source in (raw_fa.get("availableAtSources") or [])
                        if str(source or "").strip()
                    ],
                    "officialAvailableAtRows": int(
                        raw_fa.get("officialAvailableAtRows") or 0
                    ),
                    "capturedAt": raw_fa.get("capturedAt"),
                }
            else:
                fa_summary = {
                    "schemaVersion": None,
                    "status": "no_pack",
                    "reason": "fa_pit_missing",
                    "pitReady": False,
                    "distress": False,
                    "firstAvailableAt": None,
                    "statementAvailableAt": None,
                    "rowsTotal": 0,
                    "rowsWithAvailableAt": 0,
                    "availableAtSources": [],
                    "officialAvailableAtRows": 0,
                    "capturedAt": None,
                }
            if not fa_summary["pitReady"]:
                gaps.append("fa_pit_missing")
                if exchange and exchange != "BME":
                    gaps.append("fa_source_not_available_for_market")
            if fa_summary["distress"]:
                warnings.append("fa_distress")

        # Fecha mínima certificable: warmup (60 sesiones), liquidez (20),
        # sector y primer FA disponible. Si algún componente falta, se declara
        # el hueco en ``earliestCertifiableDateGaps`` y la fecha queda nula.
        valid_days = _valid_session_days(bars)
        warmup_day = _nth_day(valid_days, FUNNEL_WARMUP_SESSIONS - 1)
        liquidity_day = _nth_day(valid_days, MIN_LIQUIDITY_SESSIONS - 1)
        fa_first_day: str | None = None
        if fa_summary is not None:
            fa_first_day = fa_summary.get("firstAvailableAt")
        earliest_parts: list[str] = []
        earliest_missing: list[str] = []
        if warmup_day is None:
            earliest_missing.append("warmup_sessions_insufficient")
        else:
            earliest_parts.append(warmup_day)
        if liquidity_day is None:
            earliest_missing.append("liquidity_sessions_insufficient")
        else:
            earliest_parts.append(liquidity_day)
        if sector_day is None:
            earliest_missing.append("sector_missing")
        elif not allow_sector_as_of_fallback:
            # Con fallback sectorial declarado la fecha real de la observación
            # no impone mínima (se usa aunque sea posterior, con aviso).
            earliest_parts.append(sector_day)
        if fa_required:
            if fa_first_day is None:
                earliest_missing.append("fa_pit_missing")
            else:
                earliest_parts.append(fa_first_day)
        earliest_certifiable: str | None = None
        if not earliest_missing and earliest_parts:
            earliest_certifiable = max(earliest_parts)
            if t0_date is not None:
                earliest_day = _parse_day(earliest_certifiable)
                if earliest_day is not None and t0_date < earliest_day:
                    gaps.append("t0_before_earliest_certifiable")

        row_messages = _messages_for(gaps)
        warning_messages = _messages_for(warnings)
        rows.append(
            {
                "key": key,
                "instrumentId": instrument_id,
                "symbol": str(instrument.symbol or "").strip(),
                "exchange": exchange,
                "currency": currency,
                "sector": sector or None,
                "sectorAsOf": sector_as_of or None,
                "sectorSource": sector_source or None,
                "sectorReference": sector_reference or None,
                "sectorSourceVersion": sector_version or None,
                "sectorRetrievedAt": sector_retrieved_at or None,
                "faSchemaVersion": (
                    fa_summary.get("schemaVersion") if fa_summary else None
                ),
                "faPitStatus": (
                    fa_summary.get("status") if fa_summary else None
                ),
                "faPitReady": (
                    bool(fa_summary.get("pitReady")) if fa_summary else None
                ),
                "faFirstAvailableAt": fa_first_day,
                "faStatementAvailableAt": (
                    fa_summary.get("statementAvailableAt") if fa_summary else None
                ),
                "faRowsTotal": (
                    int(fa_summary.get("rowsTotal") or 0) if fa_summary else 0
                ),
                "faRowsWithAvailableAt": (
                    int(fa_summary.get("rowsWithAvailableAt") or 0)
                    if fa_summary
                    else 0
                ),
                "faAvailableAtSources": (
                    list(fa_summary.get("availableAtSources") or [])
                    if fa_summary
                    else None
                ),
                "faOfficialAvailableAtRows": (
                    int(fa_summary.get("officialAvailableAtRows") or 0)
                    if fa_summary
                    else 0
                ),
                "faCapturedAt": (
                    fa_summary.get("capturedAt") if fa_summary else None
                ),
                "warmupDate": warmup_day,
                "liquidityDate": liquidity_day,
                "earliestCertifiableDate": earliest_certifiable,
                "earliestCertifiableDateGaps": earliest_missing,
                "barsAvailable": bars_available,
                "validSessions": valid_sessions,
                "liquidityNotional": (
                    float(liquidity["liquidityNotional"])
                    if liquidity is not None
                    else None
                ),
                "liquidityAsOf": (
                    str(liquidity["liquidityAsOf"])
                    if liquidity is not None
                    else None
                ),
                "liquidityBasis": (
                    str(liquidity["liquidityBasis"])
                    if liquidity is not None
                    else None
                ),
                "liquiditySessions": (
                    int(liquidity["liquiditySessions"])
                    if liquidity is not None
                    else 0
                ),
                "liquidityCurrency": (
                    str(liquidity["liquidityCurrency"])
                    if liquidity is not None and "liquidityCurrency" in liquidity
                    else None
                ),
                "gaps": gaps,
                "blockingGaps": list(gaps),
                "warnings": warnings,
                "messages": row_messages,
                "warningMessages": warning_messages,
            }
        )

    if len(known_currencies) > 1:
        mixed = "currency_mixed:" + ",".join(sorted(known_currencies))
        global_gaps.append(mixed)
        mixed_message = gap_message(mixed)
        for row in rows:
            row["gaps"].append("currency_mixed")
            row["blockingGaps"].append("currency_mixed")
            if mixed_message not in row["messages"]:
                row["messages"].append(mixed_message)

    for row in rows:
        if row["warnings"]:
            global_warnings.extend(
                f"{row['key']}:{gap}" for gap in row["warnings"]
            )

    ok = (
        bool(rows)
        and not global_gaps
        and all(not row["gaps"] for row in rows)
    )
    ready_count = sum(1 for row in rows if not row["gaps"])
    ready_symbols = sorted(
        symbol
        for symbol in (
            str(row.get("symbol") or row.get("key") or "").strip()
            for row in rows
            if not row["gaps"]
        )
        if symbol
    )
    return {
        "schemaVersion": PREFLIGHT_SCHEMA_VERSION,
        "ok": ok,
        "t0": t0_text,
        "gaps": global_gaps,
        "blockingGaps": list(global_gaps),
        "warnings": sorted(set(global_warnings)),
        "gapMessages": _messages_for(global_gaps),
        "summary": {
            "total": len(rows),
            "ready": ready_count,
            "blocked": len(rows) - ready_count,
            "readySymbols": ready_symbols,
        },
        "instruments": rows,
    }


def empty_preflight_report(*, t0: str) -> dict[str, Any]:
    """Informe base para universos bloqueados antes de resolver instrumentos."""
    return {
        "schemaVersion": PREFLIGHT_SCHEMA_VERSION,
        "ok": False,
        "t0": str(t0 or "").strip()[:10],
        "gaps": [],
        "blockingGaps": [],
        "warnings": [],
        "gapMessages": [],
        "summary": {
            "total": 0,
            "ready": 0,
            "blocked": 0,
            "readySymbols": [],
        },
        "instruments": [],
    }

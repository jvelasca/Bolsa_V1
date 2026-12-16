"""Validador puro y fail-closed de integridad OHLCV (A-03).

Detecta y rechaza con motivo por fila/sesión:

* duplicados exactos ``(instrumentId, timeframe, timestamp)``;
* duplicados de sesión diaria (misma fecha con distinto timestamp);
* barras futuras respecto al corte de decisión ``as_of``;
* barras corruptas (no finitas, precios no positivos, ``high``/``low`` incoherentes,
  volumen negativo, timestamp sin zona o inválido);
* sesiones ausentes según un manifiesto de calendario versionado (A-07).

**No interpola ni rellena huecos.** Una sesión ausente es un defecto declarado,
nunca una vela inventada. El validador no lee BD ni reloj: es determinista y puro.
"""
from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any

from bolsa_market.market_calendar import MarketCalendarManifest

OHLCV_INTEGRITY_SCHEMA_VERSION = "ohlcv-integrity-v1"


@dataclass(frozen=True, slots=True)
class OhlcvIssue:
    """Defecto localizado con motivo estable y fila/sesión señalada."""

    code: str
    reason: str
    row_index: int | None = None
    instrument_id: str | None = None
    timeframe: str | None = None
    timestamp: str | None = None
    session: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "reason": self.reason,
            "rowIndex": self.row_index,
            "instrumentId": self.instrument_id,
            "timeframe": self.timeframe,
            "timestamp": self.timestamp,
            "session": self.session,
        }


@dataclass(frozen=True, slots=True)
class ValidatedOhlcvRow:
    """Fila OHLCV ya validada (aún puede ser rechazada si duplica)."""

    index: int
    instrument_id: str
    timeframe: str
    timestamp: datetime
    timestamp_text: str
    session: date
    open: float
    high: float
    low: float
    close: float
    volume: float


@dataclass(frozen=True, slots=True)
class OhlcvIntegrityReport:
    schema_version: str
    ok: bool
    issues: tuple[OhlcvIssue, ...]
    rows_checked: int
    rows_accepted: int
    rows_rejected: int
    accepted_sessions: tuple[str, ...] = ()
    instruments: tuple[str, ...] = ()
    rows: tuple[ValidatedOhlcvRow, ...] = ()

    def accepted_rows(self) -> tuple[ValidatedOhlcvRow, ...]:
        """Filas aceptadas (inmutable); vacío si el informe no es ``ok``."""
        return self.rows if self.ok else ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "schemaVersion": self.schema_version,
            "ok": self.ok,
            "rowsChecked": self.rows_checked,
            "rowsAccepted": self.rows_accepted,
            "rowsRejected": self.rows_rejected,
            "acceptedSessions": list(self.accepted_sessions),
            "instruments": list(self.instruments),
            "issues": [issue.to_dict() for issue in self.issues],
            "issueCount": len(self.issues),
        }


class OhlcvInterpolationError(ValueError):
    """Se intentó interpolar/rellenar una sesión ausente (prohibido)."""


def _as_mapping(row: Any) -> Mapping[str, Any]:
    if isinstance(row, Mapping):
        return row
    return {
        "instrumentId": getattr(row, "instrument_id", None) or getattr(row, "instrumentId", None),
        "timeframe": getattr(row, "timeframe", None),
        "timestamp": getattr(row, "timestamp", None),
        "open": getattr(row, "open", None),
        "high": getattr(row, "high", None),
        "low": getattr(row, "low", None),
        "close": getattr(row, "close", None),
        "volume": getattr(row, "volume", None),
    }


def _number(raw: Any) -> tuple[float | None, str | None]:
    if raw is None or isinstance(raw, bool):
        return None, "missing"
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return None, "not_numeric"
    if not math.isfinite(value):
        return None, "non_finite"
    return value, None


def _parse_timestamp(raw: Any) -> tuple[datetime | None, str | None]:
    if isinstance(raw, datetime):
        parsed = raw
    elif isinstance(raw, date):
        return None, "timestamp_timezone_missing"
    else:
        text = str(raw or "").strip()
        if not text:
            return None, "timestamp_missing"
        # Se exige componente de hora + zona; una fecha desnuda no permite auditar PIT.
        normalized = text[:-1] + "+00:00" if text.endswith(("Z", "z")) else text
        try:
            parsed = datetime.fromisoformat(normalized)
        except ValueError:
            return None, "timestamp_invalid"
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None, "timestamp_timezone_missing"
    return parsed, None


def _parse_cutoff(as_of: Any) -> tuple[datetime | date | None, str | None]:
    if as_of is None:
        return None, None
    if isinstance(as_of, datetime):
        if as_of.tzinfo is None or as_of.utcoffset() is None:
            return None, "as_of_timezone_missing"
        return as_of, None
    if isinstance(as_of, date):
        return as_of, None
    text = str(as_of or "").strip()
    if not text:
        return None, "as_of_invalid"
    if len(text) == 10:
        try:
            return date.fromisoformat(text), None
        except ValueError:
            return None, "as_of_invalid"
    normalized = text[:-1] + "+00:00" if text.endswith(("Z", "z")) else text
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        return None, "as_of_invalid"
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None, "as_of_timezone_missing"
    return parsed, None


def validate_ohlcv_bars(
    rows: Sequence[Any],
    *,
    instrument_id: str | None = None,
    timeframe: str = "1d",
    as_of: Any | None = None,
    calendar_manifest: MarketCalendarManifest | None = None,
    require_sessions: bool = True,
    forbid_interpolation: bool = True,
) -> OhlcvIntegrityReport:
    """Valida una secuencia de barras y devuelve informe con motivos por fila/sesión.

    ``as_of`` es el corte de decisión: toda barra posterior se rechaza como futura.
    Si se aporta ``calendar_manifest`` (A-07), las fechas faltantes entre la primera y
    la última sesión observada (dentro de cobertura) se declaran ``missing_session``.
    """
    issues: list[OhlcvIssue] = []
    cutoff, cutoff_error = _parse_cutoff(as_of)
    if cutoff_error:
        issues.append(OhlcvIssue(code=cutoff_error, reason="corte de decisión inválido"))

    validated: list[ValidatedOhlcvRow] = []
    timestamps_text: dict[int, str] = {}
    for index, raw in enumerate(rows):
        mapping = _as_mapping(raw)
        row_instrument = str(
            mapping.get("instrumentId")
            or mapping.get("instrument_id")
            or instrument_id
            or ""
        ).strip()
        row_tf = str(mapping.get("timeframe") or timeframe or "1d").strip()
        ts_raw = mapping.get("timestamp")
        ts_text = str(ts_raw) if ts_raw is not None else None
        if not row_instrument:
            issues.append(
                OhlcvIssue(
                    code="instrument_missing",
                    reason="instrumentId ausente",
                    row_index=index,
                    timeframe=row_tf,
                    timestamp=ts_text,
                )
            )
            continue
        parsed_ts, ts_error = _parse_timestamp(ts_raw)
        if ts_error or parsed_ts is None:
            issues.append(
                OhlcvIssue(
                    code=ts_error or "timestamp_invalid",
                    reason=f"timestamp inválido ({ts_error})",
                    row_index=index,
                    instrument_id=row_instrument,
                    timeframe=row_tf,
                    timestamp=ts_text,
                )
            )
            continue

        values: dict[str, float] = {}
        row_bad = False
        for field_name in ("open", "high", "low", "close", "volume"):
            number, number_error = _number(mapping.get(field_name))
            if number_error is not None or number is None:
                issues.append(
                    OhlcvIssue(
                        code=(
                            "volume_non_finite"
                            if field_name == "volume" and number_error == "non_finite"
                            else f"{field_name}_{number_error or 'invalid'}"
                        ),
                        reason=f"{field_name} inválido ({number_error})",
                        row_index=index,
                        instrument_id=row_instrument,
                        timeframe=row_tf,
                        timestamp=ts_text,
                    )
                )
                row_bad = True
                continue
            values[field_name] = number
        if row_bad:
            continue

        for field_name in ("open", "high", "low", "close"):
            if values[field_name] <= 0:
                issues.append(
                    OhlcvIssue(
                        code="price_non_positive",
                        reason=f"{field_name} <= 0",
                        row_index=index,
                        instrument_id=row_instrument,
                        timeframe=row_tf,
                        timestamp=ts_text,
                    )
                )
                row_bad = True
        if values["volume"] < 0:
            issues.append(
                OhlcvIssue(
                    code="volume_negative",
                    reason="volume < 0",
                    row_index=index,
                    instrument_id=row_instrument,
                    timeframe=row_tf,
                    timestamp=ts_text,
                )
            )
            row_bad = True
        o, h, low, c = (
            values["open"],
            values["high"],
            values["low"],
            values["close"],
        )
        if h < low or h < max(o, c, low) or low > min(o, c, h):
            issues.append(
                OhlcvIssue(
                    code="ohlc_incoherent",
                    reason=f"OHLC incoherente open={o} high={h} low={low} close={c}",
                    row_index=index,
                    instrument_id=row_instrument,
                    timeframe=row_tf,
                    timestamp=ts_text,
                )
            )
            row_bad = True
        if row_bad:
            continue

        tz = calendar_manifest.timezone if calendar_manifest is not None else UTC
        session = parsed_ts.astimezone(tz).date()
        if cutoff is not None:
            if isinstance(cutoff, datetime):
                is_future = parsed_ts.astimezone(UTC) > cutoff.astimezone(UTC)
            else:
                is_future = session > cutoff
            if is_future:
                issues.append(
                    OhlcvIssue(
                        code="future_bar",
                        reason=f"barra futura respecto a as_of={cutoff}",
                        row_index=index,
                        instrument_id=row_instrument,
                        timeframe=row_tf,
                        timestamp=ts_text,
                        session=session.isoformat(),
                    )
                )
                continue

        validated.append(
            ValidatedOhlcvRow(
                index=index,
                instrument_id=row_instrument,
                timeframe=row_tf,
                timestamp=parsed_ts,
                timestamp_text=ts_text or parsed_ts.isoformat(),
                session=session,
                open=o,
                high=h,
                low=low,
                close=c,
                volume=values["volume"],
            )
        )
        timestamps_text[index] = ts_text or parsed_ts.isoformat()

    # Duplicados exactos y de sesión. No se oculta "la última gana": ambos se reportan.
    seen_exact: dict[tuple[str, str, datetime], ValidatedOhlcvRow] = {}
    seen_session: dict[tuple[str, str, date], ValidatedOhlcvRow] = {}
    accepted: list[ValidatedOhlcvRow] = []
    for row in validated:
        exact_key = (row.instrument_id, row.timeframe, row.timestamp.astimezone(UTC))
        if exact_key in seen_exact:
            issues.append(
                OhlcvIssue(
                    code="duplicate_bar",
                    reason="duplicado exacto (instrumentId, timeframe, timestamp)",
                    row_index=row.index,
                    instrument_id=row.instrument_id,
                    timeframe=row.timeframe,
                    timestamp=row.timestamp_text,
                    session=row.session.isoformat(),
                )
            )
            continue
        seen_exact[exact_key] = row
        if row.timeframe.lower() in ("1d", "d1", "daily"):
            session_key = (row.instrument_id, row.timeframe.lower(), row.session)
            if session_key in seen_session:
                issues.append(
                    OhlcvIssue(
                        code="duplicate_session",
                        reason="duplicado de sesión diaria (misma fecha, distinto timestamp)",
                        row_index=row.index,
                        instrument_id=row.instrument_id,
                        timeframe=row.timeframe,
                        timestamp=row.timestamp_text,
                        session=row.session.isoformat(),
                    )
                )
                continue
            seen_session[session_key] = row
        accepted.append(row)

    # Sesiones ausentes según calendario versionado (solo si hay manifiesto).
    if calendar_manifest is not None and require_sessions and accepted:
        by_instrument: dict[str, list[date]] = {}
        for row in accepted:
            if row.timeframe.lower() in ("1d", "d1", "daily"):
                by_instrument.setdefault(row.instrument_id, []).append(row.session)
        for inst in sorted(by_instrument):
            days = sorted(set(by_instrument[inst]))
            if len(days) < 2:
                continue
            expected = calendar_manifest.trading_days(days[0], days[-1])
            present = set(days)
            for day in expected:
                if day not in present:
                    issues.append(
                        OhlcvIssue(
                            code="missing_session",
                            reason=f"sesión de calendario ausente: {day.isoformat()}",
                            instrument_id=inst,
                            timeframe="1d",
                            session=day.isoformat(),
                        )
                    )

    if forbid_interpolation:
        # Regla explícita: el validador nunca añade filas. Si el caller intentó
        # marcar filas como interpoladas, se rechaza de forma fail-closed.
        for row in rows:
            if isinstance(row, Mapping) and bool(
                row.get("interpolated") or row.get("isInterpolated")
            ):
                issues.append(
                    OhlcvIssue(
                        code="interpolated_bar_forbidden",
                        reason="barra interpolada prohibida",
                        instrument_id=str(
                            row.get("instrumentId")
                            or row.get("instrument_id")
                            or instrument_id
                            or ""
                        ).strip()
                        or None,
                        timestamp=str(row.get("timestamp")) if row.get("timestamp") else None,
                    )
                )

    row_indexes = {row.index for row in accepted}
    for issue in issues:
        if issue.row_index is not None and issue.row_index not in row_indexes:
            # ya rechazada; evita doble conteo de issues sin fila
            pass
    instruments = tuple(sorted({row.instrument_id for row in accepted}))
    sessions = tuple(
        sorted({row.session.isoformat() for row in accepted if row.timeframe.lower() in ("1d", "d1", "daily")})
    )
    return OhlcvIntegrityReport(
        schema_version=OHLCV_INTEGRITY_SCHEMA_VERSION,
        ok=not issues,
        issues=tuple(issues),
        rows_checked=len(rows),
        rows_accepted=len(accepted),
        rows_rejected=max(0, len(rows) - len(accepted)),
        accepted_sessions=sessions,
        instruments=instruments,
        rows=tuple(accepted),
    )


def reject_interpolation(requested_sessions: Sequence[str], available_sessions: Sequence[str]) -> None:
    """Falla cerrada si se pide una sesión ausente para interpolar/rellenar.

    Se expone como guarda explícita para la frontera de lectura: un consumidor que
    necesite una sesión que no existe debe recibir error, no una vela fabricada.
    """
    available = {str(item).strip() for item in available_sessions if str(item).strip()}
    missing = sorted({str(item).strip() for item in requested_sessions if str(item).strip()} - available)
    if missing:
        raise OhlcvInterpolationError(f"ohlcv_interpolation_forbidden:{','.join(missing)}")


__all__ = [
    "OHLCV_INTEGRITY_SCHEMA_VERSION",
    "OhlcvIntegrityReport",
    "OhlcvInterpolationError",
    "OhlcvIssue",
    "ValidatedOhlcvRow",
    "reject_interpolation",
    "validate_ohlcv_bars",
]

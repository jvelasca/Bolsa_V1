"""V1.47 — OperationalContext / MarketSnapshot (Runtime Truth).

HTTP no transporta hechos de mercado. Tests inyectan FakeMarketDataPort
o ``build_test_operational_context``.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any, Literal, Protocol

from bolsa_analytics.cognitive.position_state import PositionState
from bolsa_market.market_calendar import (
    SessionState,
    canonical_calendar_venue,
    expected_last_daily_bar,
    resolve_session_state,
    session_is_open,
)

MarketDataPermission = Literal["FRESH", "STALE", "MISSING", "INVALID"]
PaperDeskNextAction = Literal[
    "MANTENER",
    "MONITOR",
    "SUBIR_STOP",
    "REDUCIR",
    "SALIR",
    "ESPERAR_APERTURA",
    "REVISAR_DATOS_NO_FRESCOS",
    "BLOQUEADO",
]
PaperDeskExecutedAction = Literal["NONE", "APPLIED", "DRY_RUN", "DENIED"]
PaperDeskDecisionAction = Literal["HOLD", "PROTECT", "TRAIL", "REDUCE", "EXIT", "UNKNOWN"]
PositionOperatingState = Literal[
    "OPEN_UNPROTECTED",
    "PROTECTED",
    "TRAILING",
    "PARTIALLY_REDUCED",
    "EXIT_PENDING",
    "CLOSED",
    "RECONCILIATION_ERROR",
    "RECONCILIATION_DRIFT",
]
PortfolioReconStatus = Literal["clean", "drift", "unavailable"]


def is_stop_touched(
    *,
    direction: str,
    mark: float | None,
    stop: float | None,
) -> bool:
    if mark is None or stop is None or mark <= 0 or stop <= 0:
        return False
    if direction == "long":
        return mark <= stop + 1e-9
    if direction == "short":
        return mark >= stop - 1e-9
    return False


def classify_market_data(
    *,
    last_price: float | None,
    bar_date: str | None,
    expected: date,
) -> MarketDataPermission:
    if last_price is None or last_price <= 0:
        return "MISSING" if not bar_date else "INVALID"
    if not bar_date or not str(bar_date).strip():
        return "MISSING"
    raw = str(bar_date).strip()[:10]
    try:
        d = date.fromisoformat(raw)
    except ValueError:
        return "INVALID"
    if d < expected:
        return "STALE"
    return "FRESH"


@dataclass(frozen=True, slots=True)
class MarketSnapshot:
    instrument_id: str
    last_price: float | None
    permission: MarketDataPermission
    timestamp: str | None = None
    source: str = "ohlcv"
    as_of: str | None = None
    bid: float | None = None
    ask: float | None = None
    market: str | None = None
    session: SessionState = "OPEN"

    def operable_mark(self) -> float | None:
        """Precio usable para ExitPlan. MISSING/INVALID → None (nunca actual_entry)."""
        if self.permission in ("MISSING", "INVALID"):
            return None
        if self.last_price is None or self.last_price <= 0:
            return None
        return float(self.last_price)

    def is_stale(self) -> bool:
        return self.permission == "STALE"


@dataclass(frozen=True, slots=True)
class PositionSnapshot:
    instrument_id: str
    position: PositionState
    remaining_quantity: float
    current_stop: float | None


@dataclass(frozen=True, slots=True)
class RiskSnapshot:
    instrument_id: str
    stop_touched: bool
    mark_price: float | None


@dataclass(frozen=True, slots=True)
class PortfolioSnapshot:
    account_id: str
    drift: bool
    recon_status: PortfolioReconStatus = "clean"


@dataclass(frozen=True, slots=True)
class ExecutionIntentRef:
    intent_id: str
    decision_id: str
    phase: str
    event_id: str | None = None


@dataclass(frozen=True, slots=True)
class ExecutionSnapshot:
    existing_intent_keys: frozenset[str] = field(default_factory=frozenset)
    pending_orders: tuple[str, ...] = ()
    active_intents: tuple[ExecutionIntentRef, ...] = ()
    recent_executions: tuple[str, ...] = ()
    unresolved_executions: tuple[str, ...] = ()

    def has_unresolved(self, event_id: str | None) -> bool:
        if not event_id:
            return False
        if event_id in self.existing_intent_keys:
            return True
        return event_id in self.unresolved_executions


@dataclass(frozen=True, slots=True)
class OperationalContext:
    account_id: str
    as_of: str | None
    session: SessionState
    portfolio: PortfolioSnapshot
    markets: dict[str, MarketSnapshot]
    execution: ExecutionSnapshot = field(default_factory=ExecutionSnapshot)
    trail_hint: bool = False
    trail_stop: float | None = None

    def market_for(self, instrument_id: str) -> MarketSnapshot | None:
        return self.markets.get(instrument_id)

    def market_closed(self) -> bool:
        return not session_is_open(self.session)

    def data_stale(self, instrument_id: str) -> bool:
        snap = self.market_for(instrument_id)
        return snap is None or snap.is_stale() or snap.permission in ("MISSING", "INVALID")

    def mark_price(self, instrument_id: str) -> float | None:
        snap = self.market_for(instrument_id)
        if snap is None:
            return None
        return snap.operable_mark()

    def stop_touched(self, instrument_id: str, position: PositionState) -> bool:
        mark = self.mark_price(instrument_id)
        return is_stop_touched(
            direction=position.direction,
            mark=mark,
            stop=position.current_stop,
        )

    def risk_for(self, instrument_id: str, position: PositionState) -> RiskSnapshot:
        mark = self.mark_price(instrument_id)
        return RiskSnapshot(
            instrument_id=instrument_id,
            stop_touched=self.stop_touched(instrument_id, position),
            mark_price=mark,
        )


class ExecutionTruthPort(Protocol):
    async def snapshot(self, account_id: str) -> ExecutionSnapshot: ...


class SubmitIntentExecutionTruth:
    """V1.48 — ExecutionSnapshot desde submit_intents in-flight."""

    def __init__(self, store: object) -> None:
        self._store = store

    async def snapshot(self, account_id: str) -> ExecutionSnapshot:
        lister = getattr(self._store, "list_in_flight", None)
        if lister is None:
            return ExecutionSnapshot()
        try:
            rows = await lister(account_id)
        except Exception:  # noqa: BLE001
            return ExecutionSnapshot()
        refs: list[ExecutionIntentRef] = []
        keys: list[str] = []
        unresolved: list[str] = []
        for raw in rows or ():
            intent_id = str(getattr(raw, "intent_id", None) or getattr(raw, "intentId", "") or "")
            decision_id = str(
                getattr(raw, "decision_id", None) or getattr(raw, "decisionId", "") or ""
            )
            phase = str(getattr(raw, "phase", "") or "")
            event_id = None
            if isinstance(raw, dict):
                intent_id = str(raw.get("intentId") or raw.get("intent_id") or intent_id)
                decision_id = str(raw.get("decisionId") or raw.get("decision_id") or decision_id)
                phase = str(raw.get("phase") or phase)
                event_id = raw.get("eventId") or raw.get("event_id")
            if intent_id:
                keys.append(intent_id)
            if decision_id:
                keys.append(decision_id)
            if event_id:
                event_s = str(event_id).strip()
                keys.append(event_s)
                unresolved.append(event_s)
            refs.append(
                ExecutionIntentRef(
                    intent_id=intent_id,
                    decision_id=decision_id,
                    phase=phase,
                    event_id=str(event_id).strip() if event_id else None,
                )
            )
        pending = tuple(r.intent_id for r in refs if r.phase in ("recorded", "send_attempted"))
        return ExecutionSnapshot(
            existing_intent_keys=frozenset(k for k in keys if k),
            pending_orders=pending,
            active_intents=tuple(refs),
            unresolved_executions=tuple(unresolved),
        )


class MarketDataPort(Protocol):
    async def snapshot(self, instrument_id: str) -> MarketSnapshot: ...


class FakeMarketDataPort:
    """Fixture de test — no usar en HTTP."""

    def __init__(self, snapshots: dict[str, MarketSnapshot]) -> None:
        self._snapshots = snapshots

    async def snapshot(self, instrument_id: str) -> MarketSnapshot:
        found = self._snapshots.get(instrument_id)
        if found is not None:
            return found
        return MarketSnapshot(
            instrument_id=instrument_id,
            last_price=None,
            permission="MISSING",
            source="test",
        )


class OhlcvMarketDataPort:
    """Runtime: last close + bar date → MarketSnapshot."""

    def __init__(
        self,
        ohlcv: object,
        *,
        exchange: str = "BME",
        country: str = "ES",
        now: datetime | None = None,
        source: str = "ohlcv",
        calendar_manifest: object | None = None,
        calendar_manifest_resolver: Callable[[str], Any] | None = None,
        allow_legacy_calendar: bool = False,
    ) -> None:
        self._ohlcv = ohlcv
        self._exchange = exchange
        self._country = country
        self._now = now
        self._source = source
        self._calendar_manifest = calendar_manifest
        self._calendar_manifest_resolver = calendar_manifest_resolver
        self._allow_legacy_calendar = allow_legacy_calendar

    async def snapshot(self, instrument_id: str) -> MarketSnapshot:
        close: float | None = None
        bar_date: str | None = None
        getter = getattr(self._ohlcv, "get_latest_close", None)
        date_getter = getattr(self._ohlcv, "get_latest_bar_date", None)
        try:
            if getter is not None:
                raw = await getter(instrument_id)
                if raw is not None:
                    close = float(raw)
                    if close <= 0:
                        close = None
        except (TypeError, ValueError):
            close = None
        except Exception:  # noqa: BLE001
            close = None
        try:
            if date_getter is not None:
                bar_date = await date_getter(instrument_id)
                if bar_date is not None:
                    bar_date = str(bar_date)
        except Exception:  # noqa: BLE001
            bar_date = None

        calendar_exchange = canonical_calendar_venue(
            self._exchange, country=self._country
        )
        manifest = self._calendar_manifest
        if manifest is None and self._calendar_manifest_resolver is not None:
            manifest = self._calendar_manifest_resolver(calendar_exchange)
        effective_now = self._now if self._now is not None else datetime.now(UTC)
        expected = expected_last_daily_bar(
            exchange=calendar_exchange,
            country=self._country,
            as_of=effective_now,
            manifest=manifest,  # type: ignore[arg-type]
            allow_legacy=self._allow_legacy_calendar,
        )
        permission = classify_market_data(
            last_price=close, bar_date=bar_date, expected=expected
        )
        session = resolve_session_state(
            exchange=calendar_exchange,
            country=self._country,
            as_of=effective_now,
            manifest=manifest,  # type: ignore[arg-type]
            allow_legacy=self._allow_legacy_calendar,
        )
        as_of = None
        if self._now is not None:
            as_of = self._now.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        return MarketSnapshot(
            instrument_id=instrument_id,
            last_price=close,
            permission=permission,
            timestamp=bar_date,
            source=self._source,
            as_of=as_of,
            market=self._exchange,
            session=session,
        )


class OperationalContextBuilder:
    def __init__(
        self,
        market: MarketDataPort,
        portfolio_recon: object | None = None,
        *,
        exchange: str = "BME",
        country: str = "ES",
        now: datetime | None = None,
        execution_truth: ExecutionTruthPort | None = None,
        calendar_manifest: object | None = None,
        calendar_manifest_resolver: Callable[[str], Any] | None = None,
        allow_legacy_calendar: bool = False,
    ) -> None:
        self._market = market
        self._portfolio_recon = portfolio_recon
        self._exchange = exchange
        self._country = country
        self._now = now
        self._execution_truth = execution_truth
        self._calendar_manifest = calendar_manifest
        self._calendar_manifest_resolver = calendar_manifest_resolver
        self._allow_legacy_calendar = allow_legacy_calendar

    async def build(
        self,
        account_id: str,
        instrument_ids: list[str],
        *,
        as_of: str | None = None,
        trail_hint: bool = False,
        trail_stop: float | None = None,
    ) -> OperationalContext:
        calendar_exchange = canonical_calendar_venue(
            self._exchange, country=self._country
        )
        manifest = self._calendar_manifest
        if manifest is None and self._calendar_manifest_resolver is not None:
            manifest = self._calendar_manifest_resolver(calendar_exchange)
        session = resolve_session_state(
            exchange=calendar_exchange,
            country=self._country,
            as_of=self._now if self._now is not None else datetime.now(UTC),
            manifest=manifest,  # type: ignore[arg-type]
            allow_legacy=self._allow_legacy_calendar,
        )
        recon_status: PortfolioReconStatus = "clean"
        drift = False
        lookup = self._portfolio_recon
        if lookup is not None:
            getter = getattr(lookup, "portfolio_recon_status", None)
            if getter is not None:
                try:
                    status = str(await getter(account_id))
                    if status == "drift":
                        recon_status = "drift"
                        drift = True
                    elif status == "unavailable":
                        recon_status = "unavailable"
                    else:
                        recon_status = "clean"
                except Exception:  # noqa: BLE001
                    recon_status = "unavailable"

        markets: dict[str, MarketSnapshot] = {}
        for iid in instrument_ids:
            key = str(iid).strip()
            if not key:
                continue
            markets[key] = await self._market.snapshot(key)

        execution = ExecutionSnapshot()
        if self._execution_truth is not None:
            try:
                execution = await self._execution_truth.snapshot(account_id)
            except Exception:  # noqa: BLE001
                execution = ExecutionSnapshot()

        return OperationalContext(
            account_id=account_id,
            as_of=as_of,
            session=session,
            portfolio=PortfolioSnapshot(
                account_id=account_id, drift=drift, recon_status=recon_status
            ),
            markets=markets,
            execution=execution,
            trail_hint=trail_hint,
            trail_stop=trail_stop,
        )


def build_test_operational_context(
    *,
    account_id: str = "acc-1",
    as_of: str | None = "2026-08-31",
    marks: dict[str, float] | None = None,
    permission: MarketDataPermission = "FRESH",
    session: SessionState = "OPEN",
    drift: bool = False,
    recon_status: PortfolioReconStatus | None = None,
    trail_hint: bool = False,
    trail_stop: float | None = None,
    missing: tuple[str, ...] = (),
    execution: ExecutionSnapshot | None = None,
) -> OperationalContext:
    """Solo tests — no es fuente de runtime HTTP."""
    markets: dict[str, MarketSnapshot] = {}
    for iid, price in (marks or {}).items():
        markets[iid] = MarketSnapshot(
            instrument_id=iid,
            last_price=price,
            permission=permission,
            timestamp=as_of,
            source="test",
            as_of=as_of,
            session=session,
        )
    for iid in missing:
        markets[iid] = MarketSnapshot(
            instrument_id=iid,
            last_price=None,
            permission="MISSING",
            source="test",
            session=session,
        )
    status: PortfolioReconStatus
    if recon_status is not None:
        status = recon_status
    elif drift:
        status = "drift"
    else:
        status = "clean"
    return OperationalContext(
        account_id=account_id,
        as_of=as_of,
        session=session,
        portfolio=PortfolioSnapshot(
            account_id=account_id, drift=status == "drift", recon_status=status
        ),
        markets=markets,
        execution=execution or ExecutionSnapshot(),
        trail_hint=trail_hint,
        trail_stop=trail_stop,
    )


def resolve_executed_action(
    *,
    status: str,
    reason: str | None,
) -> PaperDeskExecutedAction:
    if reason == "dry_run":
        return "DRY_RUN"
    if status == "denied":
        return "DENIED"
    if status in ("protected", "reduced", "exited"):
        return "APPLIED"
    return "NONE"


def resolve_decision_action(decision_verdict: str | None) -> PaperDeskDecisionAction:
    raw = (decision_verdict or "").strip().upper()
    if raw in ("HOLD", "PROTECT", "TRAIL", "REDUCE", "EXIT"):
        return raw  # type: ignore[return-value]
    return "UNKNOWN"


def resolve_paper_desk_next_action(
    *,
    status: str,
    decision_verdict: str | None,
    permission_reasons: tuple[str, ...] = (),
    reason: str | None = None,
    session: SessionState = "OPEN",
    executed_action: PaperDeskExecutedAction | None = None,
) -> PaperDeskNextAction:
    reasons = set(permission_reasons)
    if (
        reason in ("data_unavailable", "missing_mark_price")
        or "data_unavailable" in reasons
        or reason == "data_stale"
        or "data_stale" in reasons
    ):
        return "REVISAR_DATOS_NO_FRESCOS"
    if status == "denied":
        return "BLOQUEADO"
    if status == "held" and (
        not session_is_open(session) or reason == "queue_next_session"
    ):
        return "ESPERAR_APERTURA"
    applied = executed_action or resolve_executed_action(status=status, reason=reason)
    if applied == "APPLIED" and status in ("protected", "reduced", "exited"):
        return "MONITOR"
    if status == "protected":
        return "SUBIR_STOP"
    if status == "reduced":
        return "REDUCIR"
    if status == "exited":
        return "SALIR"
    if status == "held":
        return "MANTENER"
    if status in ("error", "no_plan", "skipped", "sell_skipped"):
        return "BLOQUEADO"
    _ = decision_verdict
    return "MANTENER"


def resolve_position_operating_state(
    *,
    position_status: str | None,
    remaining_quantity: float | None,
    quantity: float | None,
    has_trail_revision: bool,
    has_protect_revision: bool,
    recon_status: PortfolioReconStatus = "clean",
    has_unresolved_exit: bool = False,
    current_stop: float | None = None,
    initial_stop: float | None = None,
) -> PositionOperatingState:
    if recon_status == "unavailable":
        return "RECONCILIATION_ERROR"
    if recon_status == "drift":
        return "RECONCILIATION_DRIFT"
    if (position_status or "").upper() == "CLOSED":
        return "CLOSED"
    if has_unresolved_exit:
        return "EXIT_PENDING"
    qty = float(quantity or 0)
    rem = float(remaining_quantity if remaining_quantity is not None else qty)
    if qty > 0 and rem + 1e-9 < qty:
        return "PARTIALLY_REDUCED"
    if has_trail_revision:
        return "TRAILING"
    if has_protect_revision or (position_status or "").upper() == "PROTECTED":
        return "PROTECTED"
    # V2.33 — birth fill with signed structural stop is not OPEN_UNPROTECTED.
    def _finite_positive(n: float | None) -> bool:
        return n is not None and isinstance(n, (int, float)) and float(n) > 0

    if _finite_positive(current_stop) or _finite_positive(initial_stop):
        return "PROTECTED"
    return "OPEN_UNPROTECTED"


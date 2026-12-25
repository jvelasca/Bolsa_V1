"""Permiso pre-fill de aperturas (ADR-031 / Ciclo I1).

Confirm SEMI, FillPendingOrder y ``POST /portfolio/trade`` reutilizan
``allow_opening_fill`` → ``check_opening``. ExecutionRouter AUTO no se
fusiona aquí (drawdown, book max, strategy mismatch).

``portfolio_summary=None`` conserva el wiring de test legado (no aplica cesta).
OHLCV / mandates ausentes = gate DS-05 / DS-03 off (mismo patrón Confirm/Fill).
OR-4: portfolio_recon / live_recon ausentes = gate recon off; inyectados →
fail-closed + veto drift / live unavailable (venue live).
DEX-3: incident_store ausente = gate incident off; inyectado → abre INC
en drift y veta ``incident:unresolved`` mientras haya incidente activo.

``opening_decision`` devuelve el ``RiskDecision`` completo (motivos incluidos) y
``allow_opening_fill`` se queda como booleano de compatibilidad. El veto de una
lectura imposible (fail-closed) también lleva motivo, con el prefijo del gate que
no pudo medir: ``portfolio_summary:unavailable``, ``freshness:unavailable``,
``account_mandate:unavailable``, ``reconciliation:unavailable``,
``reconciliation:lifecycle_unavailable``, ``reconciliation:live_unavailable``,
``incident:unavailable``, ``sanity:unavailable``.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, date, datetime
from typing import Any, Literal, Protocol

from bolsa_analytics.cognitive.data_quality_contract import (
    DATA_QUALITY_CONTRACT_VERSION,
    build_data_quality_contract,
    build_missing_data_quality_contract,
    classify_freshness,
)
from bolsa_analytics.cognitive.portfolio_fit import BasketPosition
from bolsa_application.account_drawdown import GLOBAL_EQUITY_MARK_BOOK
from bolsa_application.account_mandate_gate import AccountMandateLookup
from bolsa_application.accounts import GetPortfolioSummary
from bolsa_application.investor_profiles import InvestorProfileStore
from bolsa_application.liquidity_pit import (
    LIQUIDITY_PIT_MIN_SESSIONS,
    PitLiquidityError,
    normalize_pit_currency,
)
from bolsa_application.operational_incident_store import (
    OperationalIncidentStore,
    sync_opening_incidents,
)
from bolsa_application.portfolio_sell_gate import (
    SellGatePolicy,
    SellIntent,
    evaluate_sell_intent,
    is_mandatory_protection_reason,
)
from bolsa_application.reconciliation_opening_gate import (
    LifecycleReconGateStatus,
    LifecycleReconLookup,
    LiveReconLookup,
    LiveReconStatus,
    PortfolioReconLookup,
    PortfolioReconStatus,
)
from bolsa_application.risk_engine import (
    DATA_FRESHNESS_MAX_AGE_SECONDS,
    RiskDecision,
    check_opening,
)
from bolsa_application.risk_runtime import effective_kill_switch
from bolsa_domain.entities.investor_profile import InvestorProfileRecord
from bolsa_domain.numeric import finite_positive


def _sell_notional_min_exempt(signal_kind: str) -> bool:
    """``True`` si la venta es de protección/cierre forzado (allowlist única)."""
    return is_mandatory_protection_reason(signal_kind)


class InstrumentSectorLookup(Protocol):
    """Puerto mínimo para resolver ``instruments.sector`` (H1)."""

    async def get_by_id(self, instrument_id: str) -> Any | None: ...


class AccountScopeLookup(Protocol):
    """Puerto mínimo para ``scope.account.active_profile_id`` (H5)."""

    async def resolve_scope(
        self, account_id: str, portfolio_id: str | None = None
    ) -> Any: ...


class LatestBarLookup(Protocol):
    """Puerto mínimo DS-05 — última barra OHLCV del instrumento."""

    async def get_latest_bar_date(
        self,
        instrument_id: str,
        *,
        timeframe: Any = ...,
    ) -> str | None: ...

    async def get_latest_close(
        self,
        instrument_id: str,
        *,
        timeframe: Any = ...,
    ) -> float | None: ...


def basket_positions_from_summary(summary: Any) -> list[BasketPosition] | None:
    """Cesta de posiciones para Fit (sector desde infra si está poblado)."""
    positions = getattr(summary, "positions", None)
    if positions is None:
        return None
    return [
        BasketPosition(
            instrument_id=getattr(p, "instrument_id", ""),
            market_value=getattr(p, "market_value", None),
            sector=getattr(p, "sector", None),
        )
        for p in positions
    ]


async def resolve_opening_profile(
    *,
    profile_store: InvestorProfileStore | None,
    accounts: AccountScopeLookup | None,
    account_id: str,
) -> InvestorProfileRecord | None:
    """H5 — perfil activo. Fail-open solo en perfil (defaults moderate)."""
    if profile_store is None or accounts is None or not account_id:
        return None
    try:
        scope = await accounts.resolve_scope(account_id)
        active_profile_id = getattr(
            getattr(scope, "account", None), "active_profile_id", None
        )
        if not active_profile_id:
            return None
        return await profile_store.get(active_profile_id)
    except Exception:  # noqa: BLE001 — perfil opcional; no tumba cesta/kill-switch
        return None


async def resolve_proposal_sector(
    *,
    instruments: InstrumentSectorLookup | None,
    instrument_id: str,
) -> str | None:
    """H1 — sector de la puesta nueva. Excepción o sin sector → None."""
    if instruments is None or not instrument_id:
        return None
    try:
        inst = await instruments.get_by_id(instrument_id)
    except Exception:  # noqa: BLE001 — sin sector no bloquea el gate de cesta
        return None
    if inst is None:
        return None
    sector = getattr(inst, "sector", None)
    if isinstance(sector, str) and sector.strip():
        return sector.strip()
    return None


async def resolve_policy_measurements(
    *,
    instruments: Any | None,
    instrument_id: str,
) -> tuple[float | None, float | None]:
    """``(market_cap_usd, None)`` desde el catálogo (P2 .183 + A-05).

    A-05: el ADV actual del catálogo (``list_trade_context_by_ids``) YA NO se usa
    como fallback para autorizar una apertura. El segundo elemento se conserva por
    compatibilidad de forma y es siempre ``None``; el único ADV admitido es el que
    devuelve el puerto PIT (``resolve_opening_liquidity``). El market cap sigue
    leyéndose de ``get_fundamentals.marketCap`` sin inventar.
    """
    if instruments is None:
        return (None, None)
    market_cap: float | None = None
    getter = getattr(instruments, "get_fundamentals", None)
    if callable(getter):
        try:
            fundamentals = await getter(instrument_id)
        except Exception:  # noqa: BLE001 — sin fundamentales no hay market cap
            fundamentals = None
        if isinstance(fundamentals, dict):
            market_cap = finite_positive(fundamentals.get("marketCap"))
    return (market_cap, None)


def _quote_field(quote: Any, *names: str) -> Any:
    if isinstance(quote, Mapping):
        for name in names:
            if name in quote:
                return quote[name]
        return None
    for name in names:
        if hasattr(quote, name):
            return getattr(quote, name)
    return None


def _parse_cutoff_date(raw: Any) -> date | None:
    text = str(raw or "").strip()
    if len(text) < 10:
        return None
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


async def resolve_opening_liquidity(
    *,
    liquidity_pit: Any | None,
    instruments: Any | None,
    instrument_id: str,
    decision_as_of: str | None,
) -> tuple[float | None, str | None]:
    """Resuelve ADV20 PIT fail-closed; devuelve ``(adv_usd, veto_reason)``.

    * Sin puerto PIT (o sin método) → ``liquidity_pit:unavailable``.
    * Excepción del puerto → ``liquidity_pit:unavailable`` (o su motivo estable).
    * Menos de 20 sesiones → ``liquidity_pit:insufficient_sessions:...``.
    * Divisa desconocida/mixta → ``liquidity_pit:currency_unknown|mixed``.
    * ``asOf`` ausente/inválido/futuro o no estrictamente anterior al corte → veto.
    * ADV no finito/no positivo → ``liquidity_pit:adv_invalid``.
    * Nunca consulta ``adv_usd`` del catálogo.
    """
    cutoff_text = str(decision_as_of or "").strip()
    if not cutoff_text:
        cutoff_text = datetime.now(UTC).date().isoformat()
    cutoff_date = _parse_cutoff_date(cutoff_text)
    if cutoff_date is None:
        return None, "liquidity_pit:decision_as_of_invalid"

    port = liquidity_pit
    if port is None and instruments is not None:
        candidate = getattr(instruments, "get_adv20_pit", None)
        if callable(candidate):
            port = instruments
    if port is None:
        return None, "liquidity_pit:unavailable"
    getter = getattr(port, "get_adv20_pit", None)
    if not callable(getter):
        return None, "liquidity_pit:unavailable"
    try:
        quote = await getter(instrument_id, as_of=cutoff_text)
    except PitLiquidityError as exc:
        return None, exc.reason
    except Exception:  # noqa: BLE001 — el puerto PIT caído nunca autoriza
        return None, "liquidity_pit:unavailable"
    if quote is None:
        return None, "liquidity_pit:unavailable"

    adv_raw = _quote_field(quote, "adv_usd", "advUsd", "liquidityNotional")
    adv = finite_positive(adv_raw)
    if adv is None:
        return None, "liquidity_pit:adv_invalid"

    sessions_raw = _quote_field(quote, "sessions", "liquiditySessions")
    if isinstance(sessions_raw, bool) or not isinstance(sessions_raw, (int, float)):
        return None, "liquidity_pit:sessions_invalid"
    sessions = int(sessions_raw)
    if float(sessions_raw) != float(sessions):
        return None, "liquidity_pit:sessions_invalid"
    if sessions < LIQUIDITY_PIT_MIN_SESSIONS:
        return (
            None,
            f"liquidity_pit:insufficient_sessions:{sessions}<{LIQUIDITY_PIT_MIN_SESSIONS}",
        )

    try:
        normalize_pit_currency(_quote_field(quote, "currency", "liquidityCurrency"))
    except PitLiquidityError as exc:
        return None, exc.reason

    quote_as_of_raw = _quote_field(quote, "as_of", "asOf", "liquidityAsOf")
    quote_as_of = _parse_cutoff_date(quote_as_of_raw)
    if quote_as_of is None:
        return None, "liquidity_pit:as_of_missing"
    if quote_as_of > cutoff_date:
        return None, "liquidity_pit:as_of_future"
    if quote_as_of >= cutoff_date:
        return None, "liquidity_pit:as_of_not_before_cutoff"
    return adv, None


def _opening_quality_contract_missing(*, reason: str) -> dict[str, Any]:
    """Contrato fail-closed explícito para salidas de apertura no medidas."""
    return build_missing_data_quality_contract(
        as_of=datetime.now(UTC).isoformat(),
        source="opening_permission",
        reason=reason,
        value_state="not_evaluated",
    )


def _deny(reason: str) -> RiskDecision:
    """Veto fail-closed con motivo y contrato de calidad explícito (nunca ausente)."""
    return RiskDecision(
        verdict="DENY",
        reasons=(reason,),
        data_quality=_opening_quality_contract_missing(reason=f"opening_denied:{reason}"),
    )


async def opening_decision(
    *,
    portfolio_summary: GetPortfolioSummary | None,
    account_id: str,
    instrument_id: str,
    symbol: str,
    trade_type: str,
    quantity: float,
    price: float,
    signal_kind: str,
    instruments: InstrumentSectorLookup | None = None,
    profile_store: InvestorProfileStore | None = None,
    accounts: AccountScopeLookup | None = None,
    ohlcv: LatestBarLookup | None = None,
    mandates: AccountMandateLookup | None = None,
    portfolio_recon: PortfolioReconLookup | None = None,
    live_recon: LiveReconLookup | None = None,
    lifecycle_recon: LifecycleReconLookup | None = None,
    broker_venue: Literal["paper", "live"] | str | None = None,
    incident_store: OperationalIncidentStore | None = None,
    instrument_data_status: Any | None = None,
    portfolio_auto_policy: Any | None = None,
    buy_period_budget: Any | None = None,
    period_budget_candidate_notional: float | None = None,
    liquidity_pit: Any | None = None,
    decision_as_of: str | None = None,
) -> RiskDecision:
    """``RiskDecision`` de ``check_opening`` con el motivo del veto.

    ``portfolio_summary=None`` → ALLOW (legado tests / sin cesta).
    Summary o lookups OHLCV/mandate/recon que lanzan → DENY (fail-closed) con el
    prefijo del gate que no pudo medir.

    ``portfolio_auto_policy`` (store con ``load(account_id)``) aporta
    ``book_max_open_positions`` y vetos de caja/gross de la política servidor.

    ``buy_period_budget`` (Fase 1 · ``2.11.210``): gasto BUY día/semana ya medido;
    con cupos activos en política enabled aplica el mismo veto que ``plan_v2_tick``.

    ``period_budget_candidate_notional``: notional a sumar al gasto (``None`` =
    ``qty×price``). Pasar ``0.0`` cuando el notional ya está en reservas del
    snapshot (fill de orden ya reservada) para no doble-contar.
    """
    if portfolio_summary is None:
        return RiskDecision(
            verdict="ALLOW",
            reasons=(),
            data_quality=_opening_quality_contract_missing(
                reason="opening_quality_not_evaluated"
            ),
        )
    try:
        summary = await portfolio_summary.execute(account_id=account_id)
    except Exception:  # noqa: BLE001 — H2: indisponibilidad = veto
        return _deny("portfolio_summary:unavailable")
    equity = float(getattr(summary, "total_equity", 0) or 0)
    positions = getattr(summary, "positions", None)
    open_positions_count = len(positions) if positions is not None else 0
    book_max_open_positions: int | None = None
    auto_policy = None
    if portfolio_auto_policy is not None:
        try:
            auto_policy = await portfolio_auto_policy.load(account_id)
        except Exception:  # noqa: BLE001 — política ilegible = veto
            return _deny("portfolio_auto_policy:unavailable")
        book_max_open_positions = int(getattr(auto_policy, "max_open_positions", 0) or 0) or None
        cash = float(getattr(summary, "cash", 0) or getattr(summary, "available_cash", 0) or 0)
        reserve = float(getattr(auto_policy, "cash_reserve_min", 0) or 0)
        if trade_type.lower() == "buy" and cash + 1e-9 < reserve:
            return _deny(f"portfolio_auto_policy:cash_reserve:{cash}<{reserve}")
        gross_max = getattr(auto_policy, "portfolio_gross_max", None)
        if trade_type.lower() == "buy" and gross_max is not None:
            invested = 0.0
            for pos in positions or []:
                invested += float(getattr(pos, "market_value", 0) or 0)
            notional = float(quantity) * float(price)
            if invested + notional > float(gross_max) + 1e-9:
                return _deny(
                    f"portfolio_auto_policy:portfolio_gross:{invested + notional}>{gross_max}"
                )
        buy_min = float(getattr(auto_policy, "buy_notional_min", 0) or 0)
        buy_max = float(getattr(auto_policy, "buy_notional_max", 0) or 0)
        if trade_type.lower() == "buy":
            notional = float(quantity) * float(price)
            if buy_min > 0 and notional + 1e-9 < buy_min:
                return _deny(f"portfolio_auto_policy:buy_notional_min:{notional}<{buy_min}")
            if buy_max > 0 and notional > buy_max + 1e-9:
                return _deny(f"portfolio_auto_policy:buy_notional_max:{notional}>{buy_max}")
            from bolsa_application.portfolio_buy_period_budget import (  # noqa: PLC0415
                buy_period_budget_reason,
            )

            candidate = (
                float(notional)
                if period_budget_candidate_notional is None
                else max(0.0, float(period_budget_candidate_notional))
            )
            reason = buy_period_budget_reason(
                auto_policy,
                buy_period_budget,
                candidate_notional=candidate,
            )
            if reason is not None:
                return _deny(f"portfolio_auto_policy:{reason}")
        # Gate común de ventas (ADR-057 §8): protección exenta con precedencia;
        # discrecional sujeta a mínimos/máximos; motivo desconocido = discrecional.
        if trade_type.lower() == "sell":
            sell_policy = SellGatePolicy(
                sell_notional_min=float(
                    getattr(auto_policy, "sell_notional_min", 50.0) or 0.0
                ),
                sell_notional_max=getattr(auto_policy, "sell_notional_max", None),
                min_rebalance_notional=float(
                    getattr(
                        auto_policy,
                        "min_rebalance_notional",
                        getattr(auto_policy, "sell_notional_min", 50.0),
                    )
                    or 0.0
                ),
                rebalance_band_pct=float(
                    getattr(auto_policy, "rebalance_band_pct", 5.0) or 0.0
                ),
                rotation_min_edge_bps=float(
                    getattr(auto_policy, "rotation_min_edge_bps", 20.0) or 0.0
                ),
                max_rotations_per_day=int(
                    getattr(auto_policy, "max_rotations_per_day", 2) or 0
                ),
            )
            sell_decision = evaluate_sell_intent(
                SellIntent(
                    reason_code=str(signal_kind or ""),
                    signal_kind=str(signal_kind or ""),
                    instrument_id=str(instrument_id or ""),
                    quantity=float(quantity),
                    price=float(price),
                ),
                sell_policy,
            )
            if not sell_decision.allowed:
                codes = sell_decision.reason_codes
                if "sell_below_min_notional" in codes:
                    reason = "sell_notional_min"
                elif "sell_position_quantity_unmeasured" in codes:
                    reason = "sell_notional_unmeasured"
                elif codes:
                    reason = codes[0]
                else:
                    reason = "sell_denied"
                return _deny(f"portfolio_auto_policy:{reason}")
            if sell_decision.planned_partial:
                return _deny(
                    "portfolio_auto_policy:sell_notional_max_partial_required"
                )
    last_bar_timestamp: str | None = None
    require_fresh_data = False
    if ohlcv is not None:
        require_fresh_data = True
        try:
            last_bar_timestamp = await ohlcv.get_latest_bar_date(instrument_id)
        except Exception:  # noqa: BLE001 — DS-05: indisponibilidad = veto
            return _deny("freshness:unavailable")
    has_open_mandate = False
    mandate_strategy_id: str | None = None
    require_account_mandate = False
    if mandates is not None:
        require_account_mandate = True
        try:
            has_open_mandate, mandate_strategy_id = (
                await mandates.get_open_mandate_for_instrument(
                    account_id, instrument_id
                )
            )
        except Exception:  # noqa: BLE001 — DS-03: indisponibilidad = veto
            return _deny("account_mandate:unavailable")
    portfolio_recon_status: PortfolioReconStatus | None = None
    live_recon_status: LiveReconStatus | None = None
    lifecycle_recon_status: LifecycleReconGateStatus | None = None
    require_recon_veto = False
    if portfolio_recon is not None:
        require_recon_veto = True
        try:
            portfolio_recon_status = await portfolio_recon.portfolio_recon_status(
                account_id
            )
        except Exception:  # noqa: BLE001 — OR-4: indisponibilidad = veto
            return _deny("reconciliation:unavailable")
    if lifecycle_recon is not None:
        require_recon_veto = True
        try:
            lifecycle_recon_status = await lifecycle_recon.lifecycle_recon_status(
                account_id
            )
        except Exception:  # noqa: BLE001 — OR-4 lifecycle: indisponibilidad = veto
            return _deny("reconciliation:lifecycle_unavailable")
    venue = (broker_venue or "paper").strip().lower()
    if live_recon is not None and venue == "live":
        require_recon_veto = True
        try:
            live_recon_status = await live_recon.live_recon_status(account_id)
        except Exception:  # noqa: BLE001 — OR-4 live: indisponibilidad = veto
            return _deny("reconciliation:live_unavailable")
    incident_status: Literal["clear", "unresolved"] | None = None
    require_incident_veto = False
    if incident_store is not None:
        require_incident_veto = True
        try:
            incident_status = await sync_opening_incidents(
                incident_store,
                account_id=account_id,
                portfolio_recon_status=portfolio_recon_status,
                live_recon_status=live_recon_status,
                broker_venue=venue,
            )
        except Exception:  # noqa: BLE001 — DEX-3: indisponibilidad = veto
            return _deny("incident:unavailable")
    sanity_warnings: tuple[str, ...] = ()
    if instrument_data_status is not None and require_fresh_data:
        try:
            status = await instrument_data_status.execute(instrument_id)
            if status is not None:
                sanity_warnings = tuple(getattr(status, "sanity_warnings", ()) or ())
        except Exception:  # noqa: BLE001 — sanity E2E: indisponibilidad = veto
            return _deny("sanity:unavailable")
    proposal_sector = await resolve_proposal_sector(
        instruments=instruments,
        instrument_id=instrument_id,
    )
    market_cap_usd, _catalog_adv_unused = await resolve_policy_measurements(
        instruments=instruments,
        instrument_id=instrument_id,
    )
    # Mantener visible el veto de cupo del libro antes del veto de liquidez PIT
    # (mismo motivo que check_opening: ``book_max_open_positions``).
    if (
        book_max_open_positions is not None
        and book_max_open_positions > 0
        and open_positions_count >= book_max_open_positions
        and (signal_kind or "").lower() != "exit"
        and trade_type.lower() == "buy"
    ):
        return _deny(
            f"book_max_open_positions:{open_positions_count}>={book_max_open_positions}"
        )
    # A-05: apertura BUY exige lectura PIT de ADV20; nunca se cae al ADV actual
    # del catálogo. Salidas/gestión de posición no pasan por liquidez de entrada.
    average_daily_volume_usd: float | None = None
    if str(trade_type or "").strip().lower() == "buy":
        average_daily_volume_usd, pit_veto = await resolve_opening_liquidity(
            liquidity_pit=liquidity_pit,
            instruments=instruments,
            instrument_id=instrument_id,
            decision_as_of=decision_as_of,
        )
        if pit_veto is not None:
            return _deny(pit_veto)
    # P2 (auditoría .183): el drawdown diario/semanal dejó de ser "opcional de hecho".
    # Este camino (Confirm / FillPendingOrder / POST /portfolio/trade) no pasaba ninguna
    # telemetría al gate, así que el circuit breaker estaba muerto aquí aunque el router
    # AUTO sí lo alimentaba. Se usa el mismo libro de marcas del proceso; sin depósito
    # inicial el máximo queda sin medición (P3) y la plantilla lo declara opcional.
    dds = GLOBAL_EQUITY_MARK_BOOK.update(account_id, equity, initial_deposit=None)
    # A-02/A-09/F1: el contrato de calidad se construye ANTES de evaluar la
    # apertura y se pasa a ``check_opening`` para que TODAS sus salidas lleven
    # exactamente el mismo contrato. Sólo publica dimensiones medidas; una
    # entrada bloqueada por calidad sigue permitiendo la salida protectora.
    try:
        quality_fields: dict[str, Any] = {}
        if ohlcv is not None and last_bar_timestamp:
            freshness_state, freshness_reason = classify_freshness(
                last_bar_timestamp,
                now=datetime.now(UTC),
                max_age_seconds=DATA_FRESHNESS_MAX_AGE_SECONDS,
            )
            quality_fields["market_data"] = {
                "value": last_bar_timestamp,
                "freshness": freshness_state,
                "source": "opening_permission",
                "version": DATA_QUALITY_CONTRACT_VERSION,
                "reason": freshness_reason,
            }
        if trade_type.lower() == "buy" and average_daily_volume_usd is not None:
            quality_fields["adv20_pit"] = {
                "value": average_daily_volume_usd,
                "freshness": "fresh",
                "source": "liquidity_pit",
                "version": DATA_QUALITY_CONTRACT_VERSION,
            }
        if quality_fields:
            quality_contract = build_data_quality_contract(
                quality_fields,
                as_of=datetime.now(UTC).isoformat(),
                provenance={
                    "source": "opening_permission",
                    "version": DATA_QUALITY_CONTRACT_VERSION,
                },
            )
        else:
            quality_contract = _opening_quality_contract_missing(
                reason="opening_quality_not_measured"
            )
    except Exception as exc:  # noqa: BLE001 — fallo de contrato = veto fail-closed
        reason = f"data_quality_contract_error:{type(exc).__name__}"
        return RiskDecision(
            verdict="DENY",
            reasons=(reason,),
            data_quality=_opening_quality_contract_missing(reason=reason),
        )
    return check_opening(
        profile=await resolve_opening_profile(
            profile_store=profile_store,
            accounts=accounts,
            account_id=account_id,
        ),
        instrument_id=instrument_id,
        symbol=symbol,
        trade_type=trade_type,
        quantity=quantity,
        price=price,
        signal_kind=signal_kind,
        equity=equity,
        open_positions_count=open_positions_count,
        auto_live=False,
        kill_switch=await effective_kill_switch(),
        portfolio_positions=basket_positions_from_summary(summary),
        proposal_sector=proposal_sector,
        market_cap_usd=market_cap_usd,
        average_daily_volume_usd=average_daily_volume_usd,
        sector=proposal_sector,
        account_daily_drawdown_pct=dds.daily_pct,
        account_weekly_drawdown_pct=dds.weekly_pct,
        account_max_drawdown_pct=dds.max_pct,
        last_bar_timestamp=last_bar_timestamp,
        require_fresh_data=require_fresh_data,
        has_open_mandate=has_open_mandate,
        mandate_strategy_id=mandate_strategy_id,
        require_account_mandate=require_account_mandate,
        portfolio_recon_status=portfolio_recon_status,
        live_recon_status=live_recon_status,
        lifecycle_recon_status=lifecycle_recon_status,
        broker_venue=venue,
        require_recon_veto=require_recon_veto,
        incident_status=incident_status,
        require_incident_veto=require_incident_veto,
        sanity_warnings=sanity_warnings,
        book_max_open_positions=book_max_open_positions,
        data_quality=quality_contract,
    )


async def allow_opening_fill(**kwargs: Any) -> bool:
    """Compatibilidad booleana de :func:`opening_decision`."""
    return bool((await opening_decision(**kwargs)).allowed)

"""AUTO 2.0 — capa de decisión V2 para el worker SIM (env-gated, default OFF).

Inserta el pipeline del Investment Operating System (OpportunityRanker →
PortfolioDecisionEngine → TradePlan) entre la señal cruda de la estrategia y la
liquidación SIM del ``AutoSimulationWorker``, **sin tocar** ledger, secuenciación por
cuenta, reconciliación ni idempotencia: el worker conserva su camino de settlement y
esta capa solo decide QUÉ propuesta emitir (o ninguna).

Activación: ``AUTO_ENGINE_SIM_V2=1`` (default OFF = comportamiento v2.39.x intacto).

Separación de responsabilidades:

* **Entradas** — los candidatos se rankean (TOP N) y se decide cada uno contra el
  snapshot de cartera con vetos fail-closed (stale/régimen/liquidez/edge/presupuesto/
  correlación/concentración/RR). El tamaño lo fija el ``RiskAllocator`` (nunca
  ``lot_qty``) y el resultado es un ``TradePlan`` que se convierte en propuesta.
* **Posiciones** — ``PositionManager`` (PositionState + ExitPlan + PositionDecision)
  sustituye la política global ``ProtectionConfig`` por geometría POR OPERACIÓN.

Fail-closed: sin snapshot fiable, sin geometría (stop) o sin edge, no se emite
propuesta. Nada aquí abre la vía LIVE (las propuestas siguen pasando por el RiskGate
y la Simulation Gate del worker).
"""

from __future__ import annotations

import logging
import math
import os
from collections.abc import Awaitable, Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from decimal import Decimal
from hashlib import sha256
from typing import Any, Final, Literal, cast

from bolsa_analytics.cognitive.auto_adaptive import (
    AdaptivePlan,
)
from bolsa_analytics.cognitive.auto_portfolio_snapshot import (
    DATA_FRESH,
    PortfolioPosition,
    build_auto_portfolio_snapshot,
)
from bolsa_analytics.cognitive.expected_value import ExpectedValue, build_expected_value
from bolsa_analytics.cognitive.market_regime_gate import (
    map_trial_regime,
    regime_is_exit_only,
)
from bolsa_analytics.cognitive.measurement import (
    MEASUREMENT_COMPLETE,
    MEASUREMENT_UNKNOWN,
)
from bolsa_analytics.cognitive.operational_governor import (
    DrawdownPolicy,
    GovernorPolicy,
    OperationalAssessment,
    assess_from_measurements,
)
from bolsa_analytics.cognitive.opportunity_ranker import (
    OPPORTUNITY_UNSCORED,
    TOP_N_EXCLUDED,
    OpportunityScore,
    rank_opportunities,
    score_opportunity,
    select_top_opportunities,
)
from bolsa_analytics.cognitive.portfolio_optimizer import (
    DEFAULT_MAX_COMBINATIONS,
    OPTIMIZER_NOT_SELECTED,
    OptimizerCandidate,
    OptimizerConstraints,
    OptimizerDecision,
    optimize_portfolio,
)
from bolsa_analytics.cognitive.portfolio_reservation import (
    PortfolioReservation,
    PortfolioRiskState,
    ReservationLedger,
    TradingCostModel,
    build_portfolio_risk_state,
    build_reservation,
    coerce_trading_cost,
    sector_risk_from_positions,
    stop_distance,
)
from bolsa_analytics.cognitive.position_state import PositionState
from bolsa_analytics.cognitive.risk_allocator import RiskAllocatorConfig
from bolsa_analytics.cognitive.signal_identity import (
    # S10 — los motivos y el claim viven en analytics (dueño de la identidad); aquí solo se
    # consumen, para que el journal y el claim no puedan divergir en el literal.
    SIGNAL_DUPLICATE,
    SIGNAL_IDENTITY_MISSING,
    SIGNAL_STALE,
    SignalIdentity,
    bar_window,
    build_signal_identity,
    claim_signal_id,
)
from bolsa_analytics.cognitive.trade_context import DEFAULT_MAX_AGE_DAYS, TradeContext
from bolsa_analytics.indicators.compute import compute_atr
from bolsa_application.auto_daily_journal import OpportunityRow
from bolsa_application.auto_investment_system import trade_plan_to_decision_package
from bolsa_application.auto_reason_codes import (
    ACTIVE_HOLD_REASONS,
    ACTIVE_STRATEGY_HOLD_EVENT,
    ADAPTIVE_STRATEGY_PAUSED,
    DIVERSIFY_PREFER_NEW_NAME,
    ENTRY_GAP_EXCEEDED,
    OPPORTUNITY_EXPIRED,
    OPPORTUNITY_REJECTED,
    OPPORTUNITY_TRADED,
    PORTFOLIO_AUTO_FEEDBACK_UNAVAILABLE,
    PORTFOLIO_AUTO_POLICY_DISABLED,
    PORTFOLIO_AUTO_POLICY_UNAVAILABLE,
    PORTFOLIO_BUY_BUDGET_UNMEASURED,
    PORTFOLIO_BUY_FROZEN,
    PROPOSAL_PRICE_INVALID,
    RESERVATION_FAILED,
)
from bolsa_application.decision_contract import DecisionPackage, GatedState
from bolsa_application.discovery_market_regime import (
    MATH_VERSION_MARKET_REGIME_V0,
    MATH_VERSION_MARKET_REGIME_V1,
    NO_REGIME,
    REGIME_HIGH_VOL,
    REGIME_LOW_VOL,
    REGIME_RANGE,
    REGIME_TREND_DOWN,
    REGIME_TREND_UP,
    classify_market_regime,
)
from bolsa_application.estudio_daily_proposals import (
    PROPOSAL_MAX_ENTRY_DIVERGENCE_PCT,
    proposal_price_conflict,
)
from bolsa_application.flags import env_finite_float, env_flag
from bolsa_application.portfolio_auto_feedback import entry_is_buy_frozen
from bolsa_application.portfolio_decision_engine import (
    DecisionReasonCode,
    PortfolioDecision,
    PortfolioDecisionConfig,
    decide_portfolio,
)
from bolsa_application.position_manager import (
    PositionManagerResult,
    PositionManagerSkip,
    manage_position_outcome,
)
from bolsa_domain.entities.cognitive_artifacts import DecisionJournalEntryRecord

logger = logging.getLogger(__name__)

V2_ENGINE_ENV = "AUTO_ENGINE_SIM_V2"

_OPERATIONAL_REGIMES: frozenset[str] = frozenset(
    {
        "BULL_TREND",
        "BEAR_TREND",
        "SIDEWAYS",
        "HIGH_VOLATILITY",
        "LOW_VOLATILITY",
        "RISK_OFF",
        "UNKNOWN",
    }
)

#: ADR-047 §2.1 — hechos MACRO de riesgo: veto global, jamás por símbolo. Se comparan
#: sobre la etiqueta CRUDA (``_coerce_operational_regime`` los colapsa a ``UNKNOWN`` y
#: perdería el hecho de riesgo).
_MACRO_ENTRY_VETO: frozenset[str] = frozenset({"RISK_OFF", "CRISIS"})


def v2_engine_enabled() -> bool:
    """Env de habilitación del pipeline AUTO 2.0 (default OFF, fail-closed)."""
    return (os.getenv(V2_ENGINE_ENV) or "").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }


def _env_float(name: str, default: float | None) -> float | None:
    """Alias histórico de :func:`bolsa_application.flags.env_finite_float`.

    Se conserva el nombre porque el módulo lo llama en varios sitios; la regla (finito
    y en rango) vive en ``flags`` desde la auditoría P9.
    """
    return env_finite_float(name, default=default)


def _env_flag(name: str, default: bool) -> bool:
    """Alias histórico de :func:`bolsa_application.flags.env_flag` (lista blanca).

    Familia "off" (``0/false/off/no/none``) ⇒ ``False``; familia "on"
    (``1/true/on/yes``) ⇒ ``True``; cualquier otra cosa (vacío incluido) ⇒ ``default``.
    Un valor basura NO activa un veto de dinero: se queda en el default.
    """
    return env_flag(name, default=default)


@dataclass(frozen=True, slots=True)
class V2Tunables:
    """Umbrales del pipeline V2 (env; defaults conservadores)."""

    top_n: int = 5
    # Umbral sobre la escala del OpportunityRanker (media ponderada 0..1). Una señal
    # que solo aporta edge (peso 0.30) + liquidez (0.10) alcanza como máximo 0.40, así
    # que el techo operativo realista está en esa banda: 0.30 exige edge sólido y
    # descarta señales tibias sin inventar componentes que la señal no aporta.
    min_edge: float = 0.30
    max_risk_per_trade_pct: float = 1.0
    max_position_pct: float = 20.0
    max_sector_pct: float | None = 40.0
    max_correlation: float | None = None
    atr_multiplier: float = 1.5
    target1_r: float = 1.0
    target2_r: float = 2.0
    # Presupuesto de riesgo abierto total, como % de equity (estado de cartera).
    risk_budget_pct: float = 6.0
    # ATR de reserva cuando la señal no lo aporta (fracción del precio).
    atr_pct_fallback: float = 0.02
    # R1: tolerancia del hueco decisión→ejecución, en ATR. ``|open(B) − close(B-1)|`` por
    # encima de este múltiplo veta la entrada (el riesgo real ya no es el presupuestado).
    max_entry_gap_atr: float = 1.0
    # V2.42 slice 2b (E2 · decisión D3): el veto por ATR real nace DESACTIVADO y detrás de
    # un tunable (``AUTO_ENGINE_SIM_V2_ATR_REQUIRED``). Primero se cablea y se MIDE qué
    # fracción de señales trae ATR real; el veto se flipea con el número delante, porque
    # ``NO ENTRY`` es un cambio de régimen en simulado. Con el flag ON, una señal sin ATR
    # real NO se sustituye por el sintético: cae por el camino normal de NO ENTRY.
    atr_required: bool = False
    # V2.40.1 (P0): NO existe ``default_edge``. El edge de una oportunidad es el que
    # declara la estrategia o el que aporta su EdgeReport persistido; si no hay ninguno
    # vale 0 (el ranker ya puntúa 0 el componente ausente) y el motor veta por
    # ``edge_below_threshold``. "No tengo edge" nunca puede leerse como "edge = 0.9".
    # Plantilla de salida (gradúa parciales de T1/T2). ``moderate`` reduce 30% en T1,
    # que es el estándar de la casa para gestión gradual; ``conservative`` (50%) y
    # ``aggressive_swing`` (0%: deja correr) quedan disponibles por env.
    exit_template: str = "moderate"
    regime_override: str | None = None
    # Timeframe de la señal (``signal_identity``): define la barra sobre la que se
    # deduplica. ``1d`` (default) evita re-emitir la MISMA señal intradía (el caso
    # real: worker cada 60s sobre una señal diaria); ``1m`` deduce a nivel de tick.
    signal_timeframe: str = "1d"
    # AUTO-1 — coste real de negociación. ACTIVO por defecto: el presupuesto de riesgo
    # debe cubrir el stop Y las fricciones (comisión + spread + slippage), no solo el stop.
    # ``AUTO_ENGINE_SIM_V2_COST_MODEL=0`` lo desactiva EXPLÍCITAMENTE y devuelve el sizing
    # histórico. ``None`` = sin modelo (mismo efecto que desactivarlo).
    cost_model: TradingCostModel | None = field(default_factory=TradingCostModel)

    # --- V2.43 / AUTO-3 — gobernador de riesgo y mercado (ENTRADAS) -------------------
    # Matemática del clasificador de régimen de barras. ``v0`` por defecto: el
    # comportamiento histórico no cambia. ``v1`` AÑADE el tramo ``low_vol`` (opt-in).
    regime_math_version: str = MATH_VERSION_MARKET_REGIME_V0
    # Flag del gobernador. OFF por defecto ⇒ el camino V2 es BYTE-IDÉNTICO: nada de lo de
    # abajo se consulta. Se flipea con el número delante (mismo patrón que el veto de ATR).
    governor_enabled: bool = False
    # Cortes de drawdown del día (% de caída desde la marca de referencia). Declarados y
    # calibrables; SIEMPRE presentes (el mecanismo no depende del flag, solo su uso).
    governor_drawdown_reduced_pct: float = 5.0
    governor_drawdown_half_pct: float = 10.0
    governor_drawdown_no_entry_pct: float = 15.0
    governor_drawdown_exit_only_pct: float = 20.0
    # Notional mínimo (estricto: ``>``) para considerar la liquidez suficiente.
    governor_min_liquidity_notional: float = 0.0
    # Factor sobre ``min_edge`` en ``ENTRY_RESTRICTED`` (>= 1: nunca relaja el listón).
    governor_restricted_edge_factor: float = 2.0
    # Corte OPT-IN de drawdown PICO-VALLE de la cuenta (%, desde el máximo de equity), no
    # la caída del día. ``None`` (default) = sin corte: el camino es byte-idéntico. Con un
    # límite, el motor veta solo APERTURAS por encima del umbral; las salidas protectoras
    # no dependen de este gate. Es independiente del flag del gobernador: quien lo enciende
    # quiere el corte aunque no quiera el resto de la tabla operativa.
    account_max_drawdown_pct: float | None = None

    # --- V2.44 / AUTO-4 — optimizador de cartera --------------------------------------
    # OFF por defecto ⇒ el camino V2 es BYTE-IDÉNTICO: no se construye ninguna candidata,
    # no se llama al optimizador y el journal no gana ninguna clave. Con ON, el ``top_n``
    # pasa a ser el tamaño del CONJUNTO CANDIDATO y la combinación la elige la cartera
    # (`portfolio_optimizer`), no el ranking.
    optimizer_enabled: bool = False
    # Tope declarado de subconjuntos a evaluar (enumeración EXACTA, no heurística). Si el
    # espacio del conjunto candidato lo supera, el optimizador NO optimiza (fail-closed) y
    # el tick cae al camino del ranking, declarándolo.
    optimizer_max_combinations: int = DEFAULT_MAX_COMBINATIONS
    # Capacidad máxima de la combinación. ``None`` ⇒ ``top_n`` (el conjunto candidato
    # entero es, como mucho, toda la cartera del tick).
    optimizer_max_positions: int | None = None

    # --- V2.47 — identidad formal de señales -------------------------------------------
    # Política de colisión de candidatas sobre el MISMO instrumento y la MISMA barra.
    # OFF (default) = comportamiento histórico: gana la de clave canónica menor (mejor
    # edge, después versión/barra/identidad) y las demás se journalizan como
    # ``signal_superseded_by_candidate`` (ya NO en silencio).
    # ON = dos ``strategy_version`` DISTINTAS sobre el mismo instrumento/barra NO se
    # colapsan: compiten como oportunidades separadas y la cartera decide (capital,
    # correlación, sector), no el dedupe ciego. Como el libro del worker sostiene una
    # posición por instrumento, si ambas son seleccionadas la segunda se declara
    # ``signal_distinct_strategy_not_representable`` (nunca se emiten dos entradas sobre
    # el mismo símbolo ni se pisa una en silencio).
    allow_distinct_strategies: bool = False

    # --- V2.48 / AUTO-8 — Adaptive AUTO ---------------------------------------------
    # OFF por defecto ⇒ el camino V2 es BYTE-IDÉNTICO: no se consulta ningún informe de
    # salud, no se rota ninguna estrategia y el tick no gana ninguna clave ``adaptive``
    # en el journal ni en el plan. Con ON, la recomendación Adaptive (rotación +
    # asignación por ``strategyVersion``) se consume como ENTRADAS del motor
    # determinista, nunca como permisos: Adaptive recomienda, el motor decide.
    adaptive_enabled: bool = False
    # Suelo de win rate (0..1] para la regla de rotación por régimen adverso: una
    # estrategia NO decisoria se pausa en ``TREND_DOWN``/``HIGH_VOL`` si su win rate
    # cae por debajo. Saneado fail-closed (ver ``_adaptive_env_overrides``).
    adaptive_win_rate_floor: float = 0.35

    def optimizer_constraints(self) -> OptimizerConstraints:
        """Restricciones duras del optimizador derivadas de los tunables (pura)."""
        return OptimizerConstraints(
            max_positions=(
                self.optimizer_max_positions
                if self.optimizer_max_positions is not None and self.optimizer_max_positions > 0
                else self.top_n
            ),
            max_sector_pct=self.max_sector_pct,
            max_correlation=self.max_correlation,
            min_liquidity_notional=self.governor_min_liquidity_notional,
            max_combinations=self.optimizer_max_combinations,
        )

    def governor_policy(self) -> GovernorPolicy:
        """Política del gobernador derivada de los tunables (pura, sin env)."""
        return GovernorPolicy(
            drawdown=DrawdownPolicy(
                reduced_pct=self.governor_drawdown_reduced_pct,
                half_pct=self.governor_drawdown_half_pct,
                no_entry_pct=self.governor_drawdown_no_entry_pct,
                exit_only_pct=self.governor_drawdown_exit_only_pct,
            ),
            min_liquidity_notional=self.governor_min_liquidity_notional,
            restricted_edge_factor=self.governor_restricted_edge_factor,
        )

    def decision_config(
        self, governor: OperationalAssessment | None = None
    ) -> PortfolioDecisionConfig:
        """Configuración del motor para este tick.

        ``governor`` (V2.43/AUTO-3) es la lectura del gobernador: con ella el tamaño se
        ESCALA (``risk_scale`` del estado) y, en ``ENTRY_RESTRICTED``, el listón de edge
        sube por ``restricted_edge_factor``. El motor además lee el PERMISO de la propia
        lectura y veta ``EXIT_ONLY``/``HALTED``. Sin lectura (``None``, flag OFF) la
        configuración es exactamente la histórica: nada se escala.
        """
        scale = 1.0
        min_edge = self.min_edge
        if governor is not None and governor.allows_new_entry:
            scale = governor.risk_scale
            if governor.state == "ENTRY_RESTRICTED":
                min_edge = self.min_edge * self.governor_restricted_edge_factor
        return PortfolioDecisionConfig(
            min_edge=min_edge,
            min_risk_reward=1.0,
            max_correlation=self.max_correlation,
            max_sector_pct=self.max_sector_pct,
            atr_multiplier=self.atr_multiplier,
            target1_r=self.target1_r,
            target2_r=self.target2_r,
            allocator=RiskAllocatorConfig(
                max_risk_per_trade_pct=self.max_risk_per_trade_pct * scale,
                max_position_pct=self.max_position_pct,
            ),
            cost_model=self.cost_model,
            governor=governor,
            account_max_drawdown_pct=self.account_max_drawdown_pct,
        )

    def decision_config_with_portfolio_policy(
        self,
        policy: Any,
        *,
        governor: Any | None = None,
    ) -> PortfolioDecisionConfig:
        """Fusiona ``PortfolioAutoPolicy`` (bandas € + %) sobre el config histórico."""
        from bolsa_application.portfolio_auto_policy import to_risk_allocator_config

        base = self.decision_config(governor=governor)
        if policy is None:
            return base
        cfg = to_risk_allocator_config(policy)
        scale = 1.0
        if governor is not None and getattr(governor, "allows_new_entry", False):
            scale = float(getattr(governor, "risk_scale", 1.0) or 1.0)
        risk_pct = cfg.max_risk_per_trade_pct
        if risk_pct is not None:
            risk_pct = float(risk_pct) * scale
        sector_raw = getattr(policy, "max_sector_exposure_pct", base.max_sector_pct)
        max_sector_pct = float(
            cast("Any", base.max_sector_pct if sector_raw is None else sector_raw)
        )
        return PortfolioDecisionConfig(
            min_edge=base.min_edge,
            min_risk_reward=base.min_risk_reward,
            max_correlation=base.max_correlation,
            max_sector_pct=max_sector_pct,
            atr_multiplier=base.atr_multiplier,
            target1_r=base.target1_r,
            target2_r=base.target2_r,
            allocator=RiskAllocatorConfig(
                max_risk_per_trade_pct=risk_pct,
                max_position_pct=cfg.max_position_pct,
                max_position_value=cfg.max_position_value,
                buy_notional_min=cfg.buy_notional_min,
                buy_notional_max=cfg.buy_notional_max,
                cash_reserve_min=cfg.cash_reserve_min,
                portfolio_gross_max=cfg.portfolio_gross_max,
            ),
            cost_model=base.cost_model,
            governor=governor,
            account_max_drawdown_pct=base.account_max_drawdown_pct,
        )


def _cost_model_from_env() -> TradingCostModel | None:
    """Modelo de coste del sizing (AUTO-1); ``None`` si se desactiva explícitamente.

    Ausencia de ``AUTO_ENGINE_SIM_V2_COST_MODEL`` ⇒ modelo ACTIVO con los defaults de la
    casa (10 bps de comisión por lado, 2 bps de spread, 5 bps de slippage por lado). Un
    valor de la familia "off" lo desactiva; los bps son calibrables por env.
    """
    raw = (os.getenv("AUTO_ENGINE_SIM_V2_COST_MODEL") or "").strip().lower()
    if raw in {"0", "false", "off", "no", "none"}:
        return None
    base = TradingCostModel()
    return TradingCostModel(
        commission_bps=_env_float(
            "AUTO_ENGINE_SIM_V2_COMMISSION_BPS", base.commission_bps
        )
        or base.commission_bps,
        spread_bps=_env_float("AUTO_ENGINE_SIM_V2_SPREAD_BPS", base.spread_bps)
        or base.spread_bps,
        slippage_bps=_env_float("AUTO_ENGINE_SIM_V2_SLIPPAGE_BPS", base.slippage_bps)
        or base.slippage_bps,
        gap_bps=_env_float("AUTO_ENGINE_SIM_V2_GAP_BPS", base.gap_bps) or base.gap_bps,
        settings=base.settings,
    )


def _optimizer_max_combinations_from_env(base: V2Tunables) -> int:
    """Tope de combinatoria del optimizador (entero > 0; cualquier otra cosa ⇒ default).

    No se "sana a medias": un valor no entero o no positivo descarta la env y queda el
    default declarado, porque el tope es la barrera que evita una explosión combinatoria.
    """
    raw = (os.getenv("AUTO_ENGINE_SIM_V2_OPT_MAX_COMBINATIONS") or "").strip()
    if not raw:
        return base.optimizer_max_combinations
    try:
        value = int(raw)
    except ValueError:
        return base.optimizer_max_combinations
    return value if value > 0 else base.optimizer_max_combinations


def _optimizer_max_positions_from_env(base: V2Tunables) -> int | None:
    """Capacidad de la combinación (entero > 0; ausencia o inválido ⇒ ``None`` = ``top_n``)."""
    raw = (os.getenv("AUTO_ENGINE_SIM_V2_OPT_MAX_POSITIONS") or "").strip()
    if not raw:
        return base.optimizer_max_positions
    try:
        value = int(raw)
    except ValueError:
        return base.optimizer_max_positions
    return value if value > 0 else base.optimizer_max_positions


def tunables_from_env() -> V2Tunables:
    """Lee los umbrales del pipeline V2 de env (valores inválidos ⇒ default seguro)."""
    base = V2Tunables()
    raw_top = (os.getenv("AUTO_ENGINE_SIM_V2_TOP_N") or "").strip()
    try:
        top_n = int(raw_top) if raw_top else base.top_n
    except ValueError:
        top_n = base.top_n
    regime_raw = (os.getenv("AUTO_ENGINE_SIM_V2_REGIME") or "").strip()
    return V2Tunables(
        top_n=top_n if top_n > 0 else base.top_n,
        min_edge=_env_float("AUTO_ENGINE_SIM_V2_MIN_EDGE", base.min_edge) or base.min_edge,
        max_risk_per_trade_pct=_env_float(
            "AUTO_ENGINE_SIM_V2_RISK_PER_TRADE_PCT", base.max_risk_per_trade_pct
        )
        or base.max_risk_per_trade_pct,
        max_position_pct=_env_float(
            "AUTO_ENGINE_SIM_V2_MAX_POSITION_PCT", base.max_position_pct
        )
        or base.max_position_pct,
        max_sector_pct=_env_float(
            "AUTO_ENGINE_SIM_V2_MAX_SECTOR_PCT", base.max_sector_pct
        ),
        max_correlation=_env_float(
            "AUTO_ENGINE_SIM_V2_MAX_CORRELATION", base.max_correlation
        ),
        atr_multiplier=_env_float(
            "AUTO_ENGINE_SIM_V2_ATR_MULT", base.atr_multiplier
        )
        or base.atr_multiplier,
        risk_budget_pct=_env_float(
            "AUTO_ENGINE_SIM_V2_RISK_BUDGET_PCT", base.risk_budget_pct
        )
        or base.risk_budget_pct,
        atr_pct_fallback=_env_float(
            "AUTO_ENGINE_SIM_V2_ATR_PCT", base.atr_pct_fallback
        )
        or base.atr_pct_fallback,
        max_entry_gap_atr=_env_float(
            "AUTO_ENGINE_SIM_V2_MAX_ENTRY_GAP_ATR", base.max_entry_gap_atr
        )
        or base.max_entry_gap_atr,
        exit_template=(os.getenv("AUTO_ENGINE_SIM_V2_EXIT_TEMPLATE") or "").strip()
        or base.exit_template,
        regime_override=regime_raw or None,
        signal_timeframe=(os.getenv("AUTO_ENGINE_SIM_V2_TIMEFRAME") or "").strip()
        or base.signal_timeframe,
        # E2: el veto por ATR real es OPT-IN explícito (default OFF).
        atr_required=_env_flag("AUTO_ENGINE_SIM_V2_ATR_REQUIRED", base.atr_required),
        # V2.43/AUTO-3 — matemática del régimen (``v0`` salvo petición explícita de ``v1``).
        regime_math_version=_regime_math_version_from_env(),
        # V2.43/AUTO-3 — gobernador de riesgo y mercado: OPT-IN explícito (default OFF) y
        # umbrales SANEADOS como bloque (ver ``_governor_env_overrides``).
        governor_enabled=_env_flag("AUTO_ENGINE_SIM_V2_GOVERNOR", base.governor_enabled),
        **_governor_env_overrides(base),
        # Corte opt-in de drawdown pico-valle de la cuenta: vacío/0/inválido = OFF.
        account_max_drawdown_pct=_account_max_dd_from_env(base),
        # V2.44/AUTO-4 — optimizador de cartera: OPT-IN explícito (default OFF) ⇒ con OFF
        # el tick es byte-idéntico al de v2.43.3.
        optimizer_enabled=_env_flag(
            "AUTO_ENGINE_SIM_V2_OPTIMIZER", base.optimizer_enabled
        ),
        optimizer_max_combinations=_optimizer_max_combinations_from_env(base),
        optimizer_max_positions=_optimizer_max_positions_from_env(base),
        cost_model=_cost_model_from_env(),
        # V2.47 — identidad formal de señales: OPT-IN explícito (default OFF ⇒ el dedupe
        # por instrumento se conserva; solo deja de ser silencioso en el journal).
        allow_distinct_strategies=_env_flag(
            "AUTO_ENGINE_SIM_V2_ALLOW_DISTINCT_STRATEGIES", base.allow_distinct_strategies
        ),
        # V2.48/AUTO-8 — Adaptive AUTO: OPT-IN explícito (default OFF ⇒ byte-idéntico).
        # El suelo de win rate se sanea como BLOQUE (ver ``_adaptive_env_overrides``).
        adaptive_enabled=_env_flag(
            "AUTO_ENGINE_SIM_V2_ADAPTIVE", base.adaptive_enabled
        ),
        **_adaptive_env_overrides(base),
    )


def _account_max_dd_from_env(base: V2Tunables) -> float | None:
    """Corte de drawdown pico-valle (%). Vacío/0/inválido ⇒ ``None`` (OFF).

    ``env_finite_float`` ya descarta ``nan``/``inf`` y valores negativos. El 0 se trata
    como OFF porque un corte de 0 % vetaría TODA apertura con cualquier caída: sería un
    apagado del motor disfrazado de configuración.
    """
    value = env_finite_float(
        "AUTO_ENGINE_SIM_V2_ACCOUNT_MAX_DD_PCT",
        default=base.account_max_drawdown_pct,
        minimum=0.0,
    )
    if value is None or value <= 0:
        return None
    return value


def _governor_env_overrides(base: V2Tunables) -> dict[str, Any]:
    """Umbrales del gobernador leídos de env, saneados como POLÍTICA completa.

    Env es entrada no confiable y ``governor_policy()`` se construye en CADA tick (también
    con el flag OFF), así que un valor incoherente no puede llegar a la política: un corte
    de drawdown no estrictamente creciente, un número no finito o un
    ``restricted_edge_factor`` que RELAJARÍA el listón harían fallar el tick por una env
    mal puesta. Regla: se valida el bloque entero y, si algo no cuadra, se descartan los
    umbrales de env y quedan los defaults declarados (fail-closed, nunca a medias).
    """
    default_cuts = [
        base.governor_drawdown_reduced_pct,
        base.governor_drawdown_half_pct,
        base.governor_drawdown_no_entry_pct,
        base.governor_drawdown_exit_only_pct,
    ]
    env_cuts = [
        _env_float("AUTO_ENGINE_SIM_V2_GOV_DD_REDUCED_PCT", base.governor_drawdown_reduced_pct),
        _env_float("AUTO_ENGINE_SIM_V2_GOV_DD_HALF_PCT", base.governor_drawdown_half_pct),
        _env_float("AUTO_ENGINE_SIM_V2_GOV_DD_NO_ENTRY_PCT", base.governor_drawdown_no_entry_pct),
        _env_float("AUTO_ENGINE_SIM_V2_GOV_DD_EXIT_ONLY_PCT", base.governor_drawdown_exit_only_pct),
    ]
    # Se valida el BLOQUE: cuatro números finitos y no negativos, estrictamente crecientes.
    # Cualquier otra cosa descarta TODOS los cortes de env (no se mezcla env con defaults).
    cuts: list[float] = default_cuts
    if all(value is not None and _is_finite_non_negative(value) for value in env_cuts):
        candidate = [float(value) for value in env_cuts if value is not None]
        if all(a < b for a, b in zip(candidate, candidate[1:], strict=False)):
            cuts = candidate

    min_liquidity = _env_float(
        "AUTO_ENGINE_SIM_V2_GOV_MIN_LIQUIDITY", base.governor_min_liquidity_notional
    )
    if min_liquidity is None or not _is_finite_non_negative(min_liquidity):
        min_liquidity = base.governor_min_liquidity_notional
    else:
        min_liquidity = float(min_liquidity)

    factor = _env_float(
        "AUTO_ENGINE_SIM_V2_GOV_RESTRICTED_EDGE_FACTOR",
        base.governor_restricted_edge_factor,
    )
    if factor is None or not _is_finite_non_negative(factor) or float(factor) < 1.0:
        factor = base.governor_restricted_edge_factor
    else:
        factor = float(factor)

    reduced, half, no_entry, exit_only = cuts
    return {
        "governor_drawdown_reduced_pct": reduced,
        "governor_drawdown_half_pct": half,
        "governor_drawdown_no_entry_pct": no_entry,
        "governor_drawdown_exit_only_pct": exit_only,
        "governor_min_liquidity_notional": float(min_liquidity),
        "governor_restricted_edge_factor": float(factor),
    }


def _adaptive_env_overrides(base: V2Tunables) -> dict[str, Any]:
    """Umbrales de Adaptive leídos de env, saneados fail-closed (nunca a medias).

    El suelo de win rate debe ser un número finito en ``(0, 0.5]``: un suelo negativo o
    ``0`` pausaría estrategias con muestra anecdótica buena (demasiado agresivo) y un
    suelo por encima de 0.5 pausaría casi todo en régimen adverso. Un valor incoherente
    descarta el suelo de env y queda el default declarado.
    """
    raw = _env_float("AUTO_ENGINE_SIM_V2_ADAPTIVE_WIN_RATE_FLOOR", base.adaptive_win_rate_floor)
    floor = base.adaptive_win_rate_floor
    if raw is not None and _is_finite_non_negative(raw) and 0.0 < float(raw) <= 0.5:
        floor = float(raw)
    return {"adaptive_win_rate_floor": floor}


def _is_finite_non_negative(value: Any) -> bool:
    """True si ``value`` es un número finito ``>= 0`` (``bool`` excluido: no es medida)."""
    if value is None or isinstance(value, bool):
        return False
    try:
        number = float(value)
    except (TypeError, ValueError):
        return False
    return number == number and abs(number) != float("inf") and number >= 0


def _regime_math_version_from_env() -> str:
    """Matemática del clasificador de régimen pedida por env (``v0`` si no se entiende).

    Familia "off"/vacío/ausente ⇒ ``v0`` (el comportamiento histórico). Familia "v1"
    (``v1``/``1``/``latest``) ⇒ ``v1``. Cualquier otro valor ⇒ ``v0``: una matemática
    desconocida no puede activarse por error, y ``v0`` es el contrato ya auditado.
    """
    raw = (os.getenv("AUTO_ENGINE_SIM_V2_REGIME_MATH") or "").strip().lower()
    if raw in {"v1", "1", "latest"}:
        return MATH_VERSION_MARKET_REGIME_V1
    return MATH_VERSION_MARKET_REGIME_V0


def edge_from_package(pkg: Any) -> float | None:
    """Edge declarado por una propuesta (``memo`` estilo ``edge=0.85``) o ``None``.

    El ``DecisionPackage`` no porta confianza; se admite un canal explícito y opcional
    en ``memo``. **Sin dato devuelve ``None``** (V2.40.1/P0: el motor AUTO no tiene
    valor de reserva — inventar un edge convierte "no sé" en "oportunidad excelente").
    El llamante decide la fuente alternativa legítima (el EdgeReport persistido de la
    estrategia); si tampoco la hay, el componente vale 0 y el motor veta.
    """
    raw = _memo_field(pkg, "edge")
    if raw is None:
        return None
    try:
        value = float(raw)
    except ValueError:
        return None
    if value != value:  # NaN
        return None
    return min(1.0, max(0.0, value))


def sector_from_package(pkg: Any) -> str | None:
    """Extrae el sector declarado por la propuesta (``memo`` estilo ``sector=tech``).

    El contrato actual no porta sector, así que la concentración sectorial solo puede
    evaluarse cuando la fuente lo declara. Sin dato ⇒ ``None`` (el motor lo trata como
    sector desconocido, nunca como "sin exposición").
    """
    raw = _memo_field(pkg, "sector")
    if raw is None:
        return None
    value = raw.strip()
    return value or None


def _memo_field(pkg: Any, key: str) -> str | None:
    """Lee ``clave=valor`` del ``memo`` de la propuesta (canal explícito y opcional)."""
    memo = getattr(pkg, "memo", None)
    if not isinstance(memo, str) or not memo:
        return None
    prefix = f"{key}="
    for chunk in memo.replace(",", " ").replace(";", " ").split():
        if chunk.startswith(prefix):
            return chunk[len(prefix) :] or None
    return None


def _coerce_operational_regime(regime: str | None) -> str:
    """Normaliza el régimen: acepta el eje operativo o la etiqueta de barras (v0)."""
    value = str(regime or "").strip().upper()
    if value in _OPERATIONAL_REGIMES:
        return value
    return map_trial_regime(regime)


@dataclass(frozen=True, slots=True)
class V2Signal:
    """Señal cruda de la estrategia para un símbolo en un tick."""

    instrument_id: str
    action: str  # "BUY" | "SELL" | "HOLD" (contrato del DecisionProvider)
    price: float
    atr: float | None = None
    edge: float | None = None  # confianza/edge de la estrategia (0..1).
    sector: str | None = None
    liquidity_notional: float | None = None
    strategy_version: str | None = None
    # 2.11.201 — identidad durable del mandato / definición (ADR-054 feedback).
    # Ancla primaria de freeze/peso; ``None`` cuando el productor no la declara.
    strategy_definition_id: str | None = None
    # H1 — identidad EXACTA de la estrategia (``preset_key``): la clave de la JOIN exacta
    # que viaja aditiva con la señal (``active-strategy:<v>::<preset>``) y aterriza en el
    # journal de decisión (``strategyPresetKey``). ``None`` cuando la fuente no la declara:
    # la ausencia es información, jamás un relleno.
    strategy_preset_key: str | None = None
    # O-6 — PROCEDENCIA de la feature que sostuvo la señal: ``"real"`` (OHLCV completo) o
    # ``"synthetic"`` (ventana close-only), y el número de barras evaluadas. Aterrizan en
    # el journal como ``featureSource``/``signalWindowBars``. ``None`` cuando el productor
    # no lo declara: misma doctrina que ``strategy_preset_key``, la ausencia es información.
    feature_source: str | None = None
    signal_window_bars: int | None = None
    # B-1 (ventana derivada) — ADITIVAS. ``warmup_bars`` es el warmup del preset medido sobre
    # la serie; ``signal_window_source`` declara de dónde salió la ventana efectiva (``env`` o
    # ``preset_warmup``). Se omiten en el journal si no hay dato (misma doctrina que O-6).
    warmup_bars: int | None = None
    signal_window_source: str | None = None
    # ADR-048 — el estado ``gated`` declarado (libro real o ``unavailable``). ``None`` cuando
    # el productor no declara libro: la ausencia viaja como ausencia, nunca como ``False``.
    gated_state: GatedState | None = None
    # B-5 — MOTIVO del HOLD que declaró el decisor (``DecisionPackage.hold_reason``). Viaja con
    # la señal para que el plan del tick pueda publicarlo: sin este eslabón el motivo moría en
    # el paquete y el journal volvía a ser mudo. ``None`` cuando el decisor no lo declara.
    hold_reason: str | None = None
    #: Frase completa del decisor para ese HOLD (``DecisionPackage.memo``), cuando la declara:
    #: es lo que añade la serie y las barras que faltan a ``warmup_insufficient``.
    hold_detail: str = ""
    # Identidad/frescura de la señal (``signal_identity``): evita que la MISMA señal
    # sobre la MISMA barra se re-emita en cada turno (worker 60s vs señal D1).
    signal_id: str = ""
    bar_timestamp: str = ""
    valid_until: str = ""
    # V2.44/AUTO-4 — geometría y economía de la oportunidad. ``target_price`` es el
    # objetivo declarado (si lo hay) y las tres medias son el valor esperado **económico**
    # que la estrategia declara sobre su propio setup: ``p_win`` (probabilidad de acierto),
    # ``avg_win_r`` (R medio de las ganadoras) y ``avg_loss_r`` (R medio de las perdedoras,
    # ``<= 0``). Son ADITIVOS y opcionales: sin ellos la oportunidad no es comparable
    # económicamente y el optimizador la declara no medible (nunca la puntúa 0).
    target_price: float | None = None
    p_win: float | None = None
    avg_win_r: float | None = None
    avg_loss_r: float | None = None
    # V2.40.1 — estado EXPLÍCITO de los gates de cartera (sector/liquidez/correlación).
    # Si se aporta, manda sobre ``sector``/``liquidity_notional`` sueltos: es la vía por
    # la que el worker comunica KNOWN/STALE/CONFLICTING/UNKNOWN sin perder información.
    trade_context: TradeContext | None = None
    # D-1 (auditoría 2) — precio de EJECUCIÓN del tick (con fuente real, ``open(B)``), si el
    # productor lo declara. ``price`` es el precio de DECISIÓN (``close(B-1)``) y ambos son
    # fronteras distintas a propósito: la geometría del parte se contrasta contra el precio
    # al que de verdad se liquida la orden, no solo contra el de la decisión. ADITIVA: sin
    # productor que la declare (``None``) el contraste usa ``price`` y el tick es Δ = 0.
    execution_price: float | None = None


@dataclass(frozen=True, slots=True)
class ActiveStrategyHold:
    """B-5 — un HOLD de la estrategia ACTIVE **con motivo declarado**.

    No es una oportunidad ni un veto de mercado: es la constancia de que la estrategia
    promovida estaba cargada y **no llegó a decidir** (señal apagada, sin definición
    ejecutable, sin barras, evaluación fallida). El worker la journaliza con su propio
    evento (``auto_reason_codes.ACTIVE_STRATEGY_HOLD_EVENT``) una sola vez por
    ``(símbolo, motivo, barra)``: el mismo hecho no se repite en cada tick de 60 s.
    """

    instrument_id: str
    reason: str
    strategy_version: str | None = None
    strategy_preset_key: str | None = None
    bar_timestamp: str = ""
    feature_source: str | None = None
    signal_window_bars: int | None = None
    #: B-1 — warmup medido del preset y origen de la ventana efectiva (ADITIVAS; se omiten
    #: en el payload si no hay dato).
    warmup_bars: int | None = None
    signal_window_source: str | None = None
    #: ADR-048 — estado ``gated`` declarado (libro real o ``unavailable``); se omite sin dato.
    gated_state: GatedState | None = None
    #: Frase completa del decisor cuando la hay (p. ej. el warmup con la serie y las barras).
    detail: str = ""

    @property
    def dedupe_key(self) -> tuple[str, str, str]:
        """Clave de no-repetición: el mismo HOLD de la misma barra se declara una vez."""
        return (self.instrument_id, self.reason, self.bar_timestamp)


def build_active_strategy_hold_journal_entry(
    hold: ActiveStrategyHold,
    *,
    actor: str,
    as_of: str,
) -> DecisionJournalEntryRecord:
    """B-5 — journal duradero de un HOLD con motivo de la estrategia ACTIVE.

    Evento PROPIO (``auto_active_strategy_hold``), no ``auto_entry_decision``: el censo de
    operabilidad de entrada sólo cuenta este último, así que declarar «la ACTIVE no llegó a
    evaluar» no puede inflar ``vetoCounted``. Las claves de procedencia (``featureSource``/
    ``signalWindowBars``) siguen la doctrina de O-6: se omiten si no hay dato.
    """
    from uuid import uuid4

    payload: dict[str, Any] = {
        "event": ACTIVE_STRATEGY_HOLD_EVENT,
        "instrumentId": hold.instrument_id,
        "action": "HOLD",
        "reasonCodes": [hold.reason],
    }
    if str(hold.strategy_version or "").strip():
        payload["strategyVersion"] = str(hold.strategy_version)
    if str(hold.strategy_preset_key or "").strip():
        payload["strategyPresetKey"] = str(hold.strategy_preset_key)
    if str(hold.bar_timestamp or "").strip():
        payload["barTimestamp"] = str(hold.bar_timestamp)
    if str(hold.feature_source or "").strip():
        payload["featureSource"] = str(hold.feature_source)
    if hold.signal_window_bars is not None and hold.signal_window_bars > 0:
        payload["signalWindowBars"] = int(hold.signal_window_bars)
    if hold.warmup_bars is not None:
        payload["warmupBars"] = int(hold.warmup_bars)
    if str(hold.signal_window_source or "").strip():
        payload["signalWindowSource"] = str(hold.signal_window_source)
    if hold.gated_state is not None:
        # ADR-048 — el estado del libro se declara con su procedencia. Sin él, «HOLD» no
        # distingue «evalué y no había señal» de «no pude leer si tenía posición».
        payload["gatedState"] = hold.gated_state.to_dict()
    if str(hold.detail or "").strip():
        payload["holdDetail"] = str(hold.detail)
    payload["dataQuality"] = _quality_contract_missing(
        as_of=as_of, source="auto_active_strategy_hold"
    )

    return DecisionJournalEntryRecord(
        id=f"JNL-{uuid4().hex[:12]}",
        decision_id=f"HLD-{uuid4().hex[:12]}",
        event_type=ACTIVE_STRATEGY_HOLD_EVENT,
        actor=actor,
        created_at=_stamp(as_of),
        instrument_id=hold.instrument_id,
        payload=payload,
    )


def active_strategy_holds(signals: Sequence[V2Signal]) -> tuple[ActiveStrategyHold, ...]:
    """B-5 — extrae las declaraciones de HOLD con motivo de las señales del tick.

    Sólo entran los HOLD cuyo motivo pertenece al vocabulario cerrado
    (``ACTIVE_HOLD_REASONS``): un motivo inventado por un decisor ajeno no se publica como si
    estuviera catalogado. El orden es el de las señales (determinista, como el resto del tick).
    """
    holds: list[ActiveStrategyHold] = []
    seen: dict[tuple[str, str, str], ActiveStrategyHold] = {}
    for signal in signals:
        if str(signal.action or "").upper() != "HOLD":
            continue
        reason = str(signal.hold_reason or "").strip()
        if reason not in ACTIVE_HOLD_REASONS:
            continue
        hold = ActiveStrategyHold(
            instrument_id=str(signal.instrument_id),
            reason=reason,
            strategy_version=signal.strategy_version,
            strategy_preset_key=signal.strategy_preset_key,
            bar_timestamp=str(signal.bar_timestamp or ""),
            feature_source=signal.feature_source,
            signal_window_bars=signal.signal_window_bars,
            warmup_bars=signal.warmup_bars,
            signal_window_source=signal.signal_window_source,
            gated_state=signal.gated_state,
            detail=str(signal.hold_detail or "").strip(),
        )
        if hold.dedupe_key in seen:
            continue
        seen[hold.dedupe_key] = hold
        holds.append(hold)
    return tuple(holds)


@dataclass(frozen=True, slots=True)
class V2TickPlan:
    """Plan de decisión del tick: propuestas de entrada + journal auditable.

    AUTO-1 — además de las propuestas, publica las **reservas vivas** del tick (identidad
    y dimensiones comprometidas) y el ``PortfolioRiskState`` resultante. Sin esto, el
    compromiso del tick solo existía como una lista local que moría al volver de la
    función: no se podía auditar qué se reservó, ni liberarlo, ni reproducirlo.
    """

    entry_packages: dict[str, DecisionPackage] = field(default_factory=dict)
    decisions: tuple[PortfolioDecision, ...] = ()
    ranked: tuple[OpportunityScore, ...] = ()
    journal_entries: tuple[DecisionJournalEntryRecord, ...] = ()
    regime: str = "UNKNOWN"
    as_of: str = ""
    reservations: tuple[PortfolioReservation, ...] = ()
    risk_state: PortfolioRiskState | None = None
    # V2.43/AUTO-3 — estado operativo EFECTIVO por candidata evaluada (``símbolo →
    # ENTRY_ALLOWED/…``), en el orden de evaluación. Es por candidata y no por tick porque
    # las bandas de volatilidad (ATR de la señal) y liquidez (su ``TradeContext``) son
    # datos DE LA CANDIDATA; el detalle completo de las tres dimensiones vive en la entrada
    # de journal de cada decisión. Vacío con el governor OFF (comportamiento actual).
    governor_states: tuple[tuple[str, str], ...] = ()
    # V2.44/AUTO-4 — decisión del optimizador de cartera (solo con el flag ON; ``None`` con
    # el flag OFF ⇒ el payload del tick es byte-idéntico al histórico).
    optimizer: OptimizerDecision | None = None
    # V2.45/AUTO-5 — embudo del tick: UNA fila por oportunidad vista, con su estado FINAL
    # auditado (``traded``/``rejected``/``expired``/``missed``) y, para las no operadas, su
    # motivo. ``seen_signals`` es el número de candidatas que compitieron (medido de forma
    # INDEPENDIENTE de las filas): si no cuadra con el número de filas, faltó una
    # oportunidad por explicar y el día lo declara (``funnel_seen_mismatch``).
    opportunities: tuple[OpportunityRow, ...] = ()
    seen_signals: int = 0
    # V2.47 — ciclo financiero por candidata evaluada (``símbolo → cycle_id``). El worker
    # lo propaga a la posición durable (``position_state`` JSONB) para que la cadena
    # señal→…→PnL sea trazable sin migración.
    cycles: tuple[tuple[str, str], ...] = ()
    # V2.48/AUTO-8 — recomendación Adaptive del tick (rotación + asignación). ``None`` con
    # el flag OFF ⇒ el payload del tick es byte-idéntico al histórico.
    adaptive: AdaptivePlan | None = None
    # B-5 — declaraciones de HOLD de la estrategia ACTIVE con motivo (configuración, definición
    # o datos). Se publican aparte del embudo: no son oportunidades (nadie las evaluó) y no son
    # vetos de entrada. Sin HOLD que declarar la tupla va vacía y el tick es byte-idéntico.
    active_strategy_holds: tuple[ActiveStrategyHold, ...] = ()

    @property
    def approved_symbols(self) -> tuple[str, ...]:
        return tuple(self.entry_packages.keys())

    def cycle_for(self, instrument_id: str) -> str | None:
        """``cycle_id`` de la candidata (o ``None`` si no se evaluó)."""
        for symbol, cycle_id in self.cycles:
            if symbol == instrument_id:
                return cycle_id
        return None


def build_worker_snapshot(
    *,
    account_id: str,
    equity: float,
    cash: float,
    open_positions: dict[str, float],
    entry_prices: dict[str, float],
    marks: dict[str, float] | None = None,
    stops: dict[str, float] | None = None,
    strategies: tuple[str, ...] = (),
    regime: str | None = None,
    risk_budget_pct: float | None = None,
    reconciliation_ok: bool = True,
    data_freshness: str = DATA_FRESH,
    sectors: dict[str, str] | None = None,
    open_orders: Any = (),
    order_book_measurement: Any = None,
    drawdown_pct: float | None = None,
    max_drawdown_pct: float | None = None,
) -> Any:
    """Construye el ``AutoPortfolioSnapshot`` desde el libro del worker (SIM).

    La foto agregada sirve de base para TODAS las decisiones del tick. El riesgo ya
    consumido se deriva de la distancia al stop de cada posición (``stops`` cuando se
    conoce, si no la implícita por ATR) y el presupuesto total de ``risk_budget_pct``
    sobre equity, de modo que el motor puede vetar por presupuesto agotado.

    ``sectors`` (V2.40.1) transmite el sector de las posiciones ABIERTAS. Sin él todas
    caían al cajón ``<unknown>``, la concentración sectorial dejaba de ser verificable y
    el motor podía evaluar un candidato solo contra sí mismo; con él, el gate
    ``sector_exposure_unverifiable`` puede distinguir "cesta opaca" de "cesta conocida".

    ``open_orders`` (V2.40.4) es el libro de órdenes PENDIENTES (fills no materializados) y
    ``order_book_measurement`` declara si ese libro se pudo leer y cuantificar del todo.
    Ambos se reenvían tal cual: el snapshot deriva de ellos ``reserved_cash`` /
    ``available_cash`` / ``pending_risk`` / ``pending_exposure``.

    ``drawdown_pct`` (V2.43/AUTO-3) es la caída MEDIDA de la cuenta desde la marca de
    referencia del día (``EquityMarkBook``), en %. El contrato es: un número SOLO se
    publica cuando la medición es completa; ``None`` significa "no medido" (y el
    gobernador lo lee como ``UNKNOWN``, nunca como 0). Con el governor OFF se pasa
    ``None``, así que el snapshot es idéntico al histórico.

    ``max_drawdown_pct`` es la caída PICO-VALLE acumulada (high-water-mark), la unidad del
    corte opt-in ``AUTO_ENGINE_SIM_V2_ACCOUNT_MAX_DD_PCT``. ``None`` = no medida (p.ej.
    ``initial_deposit <= 0``): el corte la trata como no autorizable, nunca como 0.
    """
    marks = marks or {}
    stops = stops or {}
    sectors = sectors or {}
    budget = None
    if risk_budget_pct is not None and risk_budget_pct > 0:
        budget = equity * risk_budget_pct / 100.0
    positions: list[PortfolioPosition] = []
    for symbol, qty in open_positions.items():
        if qty <= 0:
            continue
        entry = entry_prices.get(symbol)
        mark = marks.get(symbol, entry)
        mv = float(mark) * float(qty) if mark is not None else None
        unrealized = None
        if entry is not None and mark is not None:
            unrealized = (float(mark) - float(entry)) * float(qty)
        risk_amount = None
        stop = stops.get(symbol)
        if stop is not None and entry is not None:
            # La geometría la valida la MISMA casa que el resto del motor
            # (``stop_distance``): un long con ``stop >= entry`` NO tiene stop válido, así
            # que su riesgo es DESCONOCIDO (``None``), nunca un 0 declarado. Un 0 aquí
            # contaba como riesgo medido (``COMPLETE``) y el motor dejaba de vetar por
            # medición incompleta: "stop mal puesto" se leía como "posición sin riesgo".
            distance = stop_distance(
                entry=float(entry), stop=float(stop), direction=_ENTRY_DIRECTION
            )
            if distance is not None:
                risk_amount = distance * float(qty)
        sector = sectors.get(symbol)
        positions.append(
            PortfolioPosition(
                instrument_id=symbol,
                quantity=float(qty),
                market_value=mv,
                unrealized_pnl=unrealized,
                risk_amount=risk_amount,
                sector=sector if isinstance(sector, str) and sector.strip() else None,
            )
        )
    return build_auto_portfolio_snapshot(
        account_id=account_id,
        capital=equity,
        cash=cash,
        equity=equity,
        buying_power=cash,
        positions=positions,
        open_orders=open_orders,
        order_book_measurement=order_book_measurement,
        risk_budget=budget,
        active_strategies=strategies,
        market_regime=regime,
        drawdown_pct=drawdown_pct,
        max_drawdown_pct=max_drawdown_pct,
        last_reconciliation="clean" if reconciliation_ok else "attention",
        data_freshness=data_freshness,
    )


def signal_identity_for_bar(
    *,
    instrument_id: str,
    action: str,
    strategy_version: str | None,
    timeframe: str,
    moment: Any,
    extra: tuple[Any, ...] = (),
) -> SignalIdentity | None:
    """Identidad de la señal sobre la barra que contiene ``moment`` (fail-closed).

    ``None`` si el timeframe no se entiende, ``moment`` no tiene zona o falta el
    instrumento/acción: sin identidad no hay deduplicación posible, y el llamante debe
    tratarlo como "no verificable" (no como "libre de repetir").
    """
    window = bar_window(moment, timeframe)
    if window is None:
        return None
    bar_start, bar_close = window
    return build_signal_identity(
        instrument_id=instrument_id,
        strategy_version=strategy_version or "",
        timeframe=str(timeframe).strip(),
        bar_timestamp=bar_start,
        action=action,
        generated_at=moment.isoformat(),
        valid_until=bar_close,
        extra=extra,
    )


def _score_from_signal(
    signal: V2Signal,
    *,
    key: str | None = None,
    components: Mapping[str, float | None] | None = None,
) -> OpportunityScore:
    """Score de oportunidad de una señal (componentes derivados de la señal).

    ``key`` (V2.47) es la clave de candidata que el pipeline usa para identificar la
    oportunidad. Con ``allow_distinct_strategies`` puede ser ``instrumento#versión`` de
    modo que dos candidatas del mismo símbolo no colisionen en el ranking y la cartera.
    Sin ``key`` se conserva el identificador histórico (el instrumento).

    Solo ``edge``/``liquidity``/``robustness`` tienen fuente directa en la señal; el
    resto queda a 0 (fail-closed: no se inventa evidencia que la señal no aporta).
    ``regime_fit`` lo aporta el llamante vía el gate de régimen (no aquí).

    V2.88 — ``components`` (opcional) enriquece la señal con la evidencia de estrategia
    del LAB (``robustness``/``regime_fit``/``momentum``/``risk_reward``/
    ``execution_quality``) calculada por ``opportunity_evidence_adapter``. Nunca pisa el
    ``edge``/``liquidity`` de la propia señal (son su fuente directa). Con ``None`` el
    output es byte-idéntico al histórico (dedupe de candidata inalterado).

    C-3 — un componente a ``None`` (o ausente del diccionario) se pasa como ``None``, no
    como ``0.0``: el ranker lo clampa para el combinado pero NO lo cuenta como medido. El
    relleno con ``0.0`` convertía «evidencia sin ninguna métrica» en una candidata
    puntuada y la dejaba entrar al TOP.

    V2.40.1: ni el edge ni la liquidez tienen valor de reserva. Un ``edge`` ausente vale
    0 (el ranker no redistribuye pesos) y una liquidez desconocida también vale 0, en vez
    del antiguo ``1.0`` que convertía "no sé" en "liquidez perfecta". El motor, además,
    veta explícitamente por ``liquidity_unknown``/``edge_below_threshold``.

    V2.88.153 — la IDENTIDAD de la estrategia viaja con el score (``presetKey`` +
    ``version``) para que la foto durable del TOP3 pueda declarar quién ganó el ranking,
    no solo con qué nota. Es metadato: no pesa en el combinado ni altera el orden, y
    ``None`` cuando la señal no la declara (nunca se rellena).
    """
    liquidity = (
        None
        if signal.liquidity_notional is None
        else min(1.0, max(0.0, signal.liquidity_notional / 1_000_000.0))
    )
    identity = {
        "strategy_preset_key": signal.strategy_preset_key,
        "strategy_version": signal.strategy_version,
    }
    if components is None:
        return score_opportunity(
            key if key is not None else signal.instrument_id,
            edge=signal.edge,
            liquidity=liquidity,
            **identity,
        )
    return score_opportunity(
        key if key is not None else signal.instrument_id,
        edge=signal.edge,
        liquidity=liquidity,
        robustness=components.get("robustness"),
        regime_fit=components.get("regime_fit"),
        momentum=components.get("momentum"),
        risk_reward=components.get("risk_reward"),
        execution_quality=components.get("execution_quality"),
        **identity,
    )


#: Dirección de las entradas AUTO. AUTO es largo-only hoy: esta constante es la ÚNICA
#: fuente de la dirección del motor de entrada (dimensionado, snapshot y geometría
#: económica), de modo que no existan dos direcciones que puedan discrepar.
_ENTRY_DIRECTION: Final[Literal["long", "short"]] = "long"

#: Alias PÚBLICO de la dirección única del motor, para los instrumentos (p. ej. el replay
#: OOS) que necesitan estampar la dirección de un fill sin duplicar el literal y quedar
#: desincronizados si AUTO abriese entrada corta.
AUTO_ENTRY_DIRECTION: Final[Literal["long", "short"]] = _ENTRY_DIRECTION


def entry_direction(signal: V2Signal) -> Literal["long", "short"] | None:
    """Dirección de entrada soportada por esta señal, o ``None`` (no soportada).

    ``BUY`` se traduce a la dirección única del motor (``_ENTRY_DIRECTION``). Cualquier
    otra acción devuelve ``None`` **a propósito**: la capa de economía la declarará no
    soportada (``EV_DIRECTION_UNSUPPORTED``) en vez de calcular su valor esperado con la
    geometría y el coste de una larga. Cuando AUTO soporte entrada corta, este helper será
    el único sitio donde mapearla.
    """
    action = str(getattr(signal, "action", "") or "").strip().upper()
    return _ENTRY_DIRECTION if action == "BUY" else None


def _decision_config_for_tick(
    cfg: V2Tunables,
    *,
    portfolio_policy: Any | None,
    governor: Any | None = None,
) -> PortfolioDecisionConfig:
    """Config del motor: política servidor si ``enabled``; si no, tunables de entorno."""
    if portfolio_policy is not None and bool(getattr(portfolio_policy, "enabled", False)):
        return cfg.decision_config_with_portfolio_policy(
            portfolio_policy, governor=governor
        )
    return cfg.decision_config(governor=governor)


def _open_instrument_ids(snapshot: Any) -> set[str]:
    """Instrumentos con posición abierta en la foto (ids normalizados a str)."""
    out: set[str] = set()
    for pos in getattr(snapshot, "positions", ()) or ():
        iid = getattr(pos, "instrument_id", None) or getattr(pos, "symbol", None)
        if iid:
            out.add(str(iid))
    return out


def _prefer_new_names_for_diversify(
    ranked: Sequence[Any],
    *,
    open_ids: set[str],
    min_names_target: int,
) -> tuple[tuple[Any, ...], bool]:
    """Si hay menos nombres abiertos que el objetivo, prioriza candidatos nuevos.

    Preferencia estable (no veto): el orden relativo entre nuevos y entre abiertos
    se conserva; solo se adelantan los nuevos. Devuelve ``(ranked, applied)``.
    """
    if min_names_target <= 0 or len(open_ids) >= min_names_target:
        return tuple(ranked), False
    new_first = [s for s in ranked if str(getattr(s, "instrument_id", "")) not in open_ids]
    already = [s for s in ranked if str(getattr(s, "instrument_id", "")) in open_ids]
    if not new_first or not already:
        return tuple(ranked), False
    return tuple(new_first + already), True


def _optimizer_candidate(
    signal: V2Signal,
    *,
    snapshot: Any,
    cfg: V2Tunables,
    regime: str | None,
    key: str | None = None,
    portfolio_policy: Any | None = None,
) -> OptimizerCandidate:
    """Candidata del optimizador para UNA señal, con la foto de sizing del motor.

    El tamaño y el riesgo **no se estiman aquí**: se piden al MISMO motor
    (``decide_portfolio``) contra la foto INICIAL del tick, de modo que la combinación que
    elige el optimizador no pueda discrepar de lo que el motor dimensionará después. El
    gobernador NO se aplica en esta foto (se aplica en el bucle real de decisión): aquí
    solo se mide la ECONOMÍA y el encaje de cartera de la candidata.

    La geometría del valor esperado sale de la distancia de stop que el propio allocator
    calculó (``stopDistance``), no de una segunda fórmula de stop paralela.
    """
    signal_ctx = _context_for_signal(signal)
    # La MISMA geometría que usará la decisión real: si la señal no trae ATR y la política
    # no lo exige, se usa el sintético ``atr_pct_fallback`` (nunca se dimensiona el
    # optimizador con una geometría distinta a la del motor).
    atr = signal.atr
    if atr is None and signal.price > 0 and not cfg.atr_required:
        atr = signal.price * cfg.atr_pct_fallback
    direction = entry_direction(signal)
    probe = decide_portfolio(
        instrument_id=signal.instrument_id,
        direction=_ENTRY_DIRECTION,
        entry_price=signal.price if signal.price > 0 else None,
        atr=atr,
        opportunity_score=_score_from_signal(signal),
        snapshot=snapshot,
        regime=regime,
        trade_context=signal_ctx,
        config=_decision_config_for_tick(cfg, portfolio_policy=portfolio_policy),
        as_of="",
    )
    allocation = probe.allocation or {}
    quantity = _finite_or_none(allocation.get("quantity"))
    distance = _finite_or_none(allocation.get("stopDistance"))
    entry = float(signal.price) if signal.price and signal.price > 0 else None
    # La geometría se construye en la MISMA dirección que el motor dimensionó. Si la
    # acción no es una dirección soportada NO se fabrica un stop largo: se deja que la
    # capa de economía lo declare no soportado (fail-closed) en vez de calcular con el
    # modelo equivocado.
    if direction == "long":
        stop = (entry - distance) if (entry is not None and distance is not None) else None
    elif direction == "short":
        stop = (entry + distance) if (entry is not None and distance is not None) else None
    else:
        stop = None

    expected = build_expected_value(
        entry=entry,
        stop=stop,
        target=signal.target_price,
        quantity=quantity,
        p_win=signal.p_win,
        avg_win_r=signal.avg_win_r,
        avg_loss_r=signal.avg_loss_r,
        direction=direction,
        cost_model=cfg.cost_model,
    )
    return OptimizerCandidate(
        # V2.47 — el identificador de la candidata en la cartera es su CLAVE (con el dedupe
        # histórico, el instrumento). Con ``allow_distinct_strategies`` permite que dos
        # versiones del mismo símbolo compitan como oportunidades distintas. El instrumento
        # real se conserva en la señal; aquí la clave solo identifica la oportunidad.
        instrument_id=key if key is not None else signal.instrument_id,
        expected_value=expected,
        notional=_finite_or_none(allocation.get("positionValue")),
        risk_amount=_finite_or_none(allocation.get("riskAmount")),
        sector=signal_ctx.sector,
        liquidity_notional=signal_ctx.liquidity_notional,
        correlation_with_portfolio=signal_ctx.correlation,
    )


def _finite_or_none(value: Any) -> float | None:
    """Número finito de un payload serializado; cualquier otra cosa ⇒ ``None``."""
    if isinstance(value, bool) or value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number or number in (float("inf"), float("-inf")):
        return None
    return number


def _optimize_candidate_set(
    ordered: Sequence[V2Signal],
    *,
    snapshot: Any,
    cfg: V2Tunables,
    regime_for: Callable[[str], str],
    governor_blocks_new_risk: bool,
    portfolio_policy: Any | None = None,
) -> tuple[OptimizerDecision, tuple[OptimizerCandidate, ...]]:
    """Corre el optimizador sobre el conjunto candidato (el TOP N del ranking).

    ``available_cash``/``equity`` salen de la foto INICIAL del tick y el permiso de riesgo
    nuevo del gobernador (si veta aperturas, el conjunto vacío gana por construcción, no
    por un cero inventado).

    ``regime_for`` (ADR-047) resuelve el régimen del PROPIO instrumento: la economía que
    mide el optimizador tiene que salir de la MISMA barrera que decidirá después, o la
    combinación elegida discreparía del motor.

    Devuelve también las candidatas: su ``expected_value`` es la economía YA medida del
    tick y el journal la publica tal cual (V2.47) en vez de recalcularla por segunda vez.
    """
    constraints = cfg.optimizer_constraints()
    constraints = replace(
        constraints,
        available_cash=getattr(snapshot, "available_cash", None),
        equity=getattr(snapshot, "equity", None),
        new_risk_allowed=not governor_blocks_new_risk,
    )
    candidates = [
        _optimizer_candidate(
            signal,
            snapshot=snapshot,
            cfg=cfg,
            regime=regime_for(signal.instrument_id),
            key=candidate_key(
                signal, allow_distinct_strategies=cfg.allow_distinct_strategies
            ),
            portfolio_policy=portfolio_policy,
        )
        for signal in ordered
    ]
    return optimize_portfolio(candidates, constraints), tuple(candidates)


def plan_v2_tick(
    *,
    snapshot: Any,
    signals: list[V2Signal],
    regime: str | None = None,
    regime_by_symbol: Mapping[str, str] | None = None,
    tunables: V2Tunables | None = None,
    as_of: str = "",
    actor: str = "auto-2.0",
    consumed_signal_ids: Iterable[str] = (),
    halted: bool = False,
    adaptive: AdaptivePlan | None = None,
    evidence: Mapping[str, Mapping[str, float | None]] | None = None,
    daily_proposals: Mapping[str, Mapping[str, Any]] | None = None,
    portfolio_policy: Any | None = None,
    portfolio_policy_load_failed: bool = False,
    portfolio_feedback: Any | None = None,
    portfolio_feedback_load_failed: bool = False,
    buy_period_budget: Any | None = None,
    realized_net_profit: float = 0.0,
    prev_reinvest_active: bool = False,
    correlation_series: Mapping[str, Mapping[Any, float]] | None = None,
    pending_sale_cash: float = 0.0,
) -> V2TickPlan:
    """Planifica las entradas del tick: rankeo → decisión → TradePlan → propuesta.

    Solo las señales de entrada (``BUY``) compiten por el TOP N; las de salida se
    gestionan aparte (``plan_v2_position_decision``). Cada decisión (aprobada o no)
    deja una entrada de journal con sus ``reason_codes``.

    V2.40.4 — el TOP N es un **tope de evaluación**: solo ese subconjunto se decide
    contra la cartera (``TOP_N = máximo de oportunidades evaluadas``). Las candidatas
    fuera del TOP se journalizan con ``top_n_excluded`` y su score real, nunca con un
    ``edge_below_threshold`` que sería falso, y no pueden operar aunque las del TOP se
    veten.

    ``consumed_signal_ids`` son las identidades de señal YA consumidas (oportunidades
    que este worker ya emitió sobre esa misma barra). Una señal repetida se descarta
    con ``signal_duplicate`` y una señal expirada (``valid_until < as_of``) con
    ``signal_stale``; ambas quedan en el journal con su motivo, nunca en silencio.

    ``halted`` (V2.44 · AUTO-3 slice 2) es la parada DURA (``HardKillSwitch``): fuerza
    ``HALTED`` en la tabla del gobernador y veta toda apertura. Es independiente de los
    umbrales: un halt no se puede "compensar" con un eje benigno.

    ``adaptive`` (V2.48 · AUTO-8 slice 1) es la recomendación Adaptive del tick. Con
    ``None`` (flag OFF) nada cambia: el payload es byte-idéntico. Con una recomendación,
    la ROTACIÓN descarta candidatas de estrategias pausadas ANTES del ranking (con su
    motivo ``adaptive_strategy_paused``) y la ASIGNACIÓN estrecha el techo de riesgo por
    estrategia (``min(escalado_del_gobernador, multiplicador_adaptativo)``). Adaptive
    recomienda; el motor determinista (gates, gobernador, sizing) sigue decidiendo.

    ``evidence`` (V2.88 · TOP3 cross-asset) es el lookup de componentes de evidencia del
    LAB por ``instrument_id`` (``opportunity_evidence_adapter.evidence_components``): un
    ``dict[str, dict[str, float | None]]`` con ``robustness``/``regime_fit``/``momentum``/
    ``risk_reward``/``execution_quality``. Con ``None`` (o sin entrada para un
    instrumento) el scoring es byte-idéntico al histórico: solo ``edge``/``liquidity``
    aportan, el resto vale 0 (fail-closed, no se inventa evidencia). Dentro de una
    entrada, un componente a ``None`` significa NO medido: se propaga como ``None`` para
    que el ranker no lo cuente en ``measured_components`` (C-3). El lookup se indexa
    por instrumento (no por clave de candidata) porque la evidencia del campeón es una
    propiedad del ACTIVO, no de la versión concreta que dedupe la cartera.

    ``regime_by_symbol`` (ADR-047) es el régimen de barras POR SÍMBOLO del tick. Con un
    mapa presente, la barrera de cada candidata usa el régimen de SU instrumento y un
    símbolo ausente cae en ``UNKNOWN`` (fail-closed de ese símbolo): un bajista deja de
    vetar a los demás. El agregado ``regime`` se conserva como **declaración** del tick
    (``marketRegime``) y el gobernador lo sigue usando como dial de riesgo. Con ``None``
    (llamantes históricos) todo se decide con ``regime`` y el payload es byte-idéntico.

    ``daily_proposals`` (handoff ESTUDIO → AUTO) es el mapa ``instrumento → propuesta``
    ya validada por :mod:`bolsa_application.estudio_daily_proposals`. Cuando existe
    para una candidata, el plan conserva la identidad del parte (``planId``), la
    geometría publicada (entrada/stop/objetivo) y la señal adoptada viaja ya en
    ``V2Signal.signal_id``: el ciclo durable nace con la MISMA identidad que el usuario
    vio en pantalla. Con ``None`` (o sin entrada) el tick es byte-idéntico al histórico.
    La geometría se contrasta con ``V2Signal.execution_price`` cuando el productor lo
    declara (precio de FILL, ``open(B)``) y con ``V2Signal.price`` (decisión) en caso
    contrario: el veto de precio tiene que medir el precio al que se ejecuta la orden.

    ``portfolio_policy`` (Fase 0 · ADR-054): política de cartera por cuenta. Con
    ``None`` (tests / sin store) el sizing sigue siendo el de entorno (Δ = 0). Con
    objeto y ``enabled=False`` se vetan nuevas entradas BUY
    (``portfolio_auto_policy_disabled``). Con ``enabled=True`` el sizing usa
    ``decision_config_with_portfolio_policy``.

    ``portfolio_feedback`` (Fase 2 slice A · ADR-054): estado rehidratado del bucle
    (``buy_frozen`` / pesos). Con ``None`` o ``feedbackMode=off`` el tick es idéntico
    a Fase 0. Con estado activo, un freeze veta BUY (``portfolio_buy_frozen``) y el
    peso escala el techo de riesgo por operación. Fallo de carga ⇒ fail-closed
    (``portfolio_auto_feedback_unavailable``).

    ``buy_period_budget`` (Fase 1 · ``2.11.210``): snapshot de gasto BUY día/semana.
    Con cupos en política enabled y gasto ≥ max ⇒ veto BUY
    (``portfolio_buy_day/week_budget_exceeded``). Gasto ilegible ⇒
    ``portfolio_buy_budget_unmeasured``.
    """
    cfg = tunables if tunables is not None else V2Tunables()
    policy_enabled = bool(
        portfolio_policy is not None
        and getattr(portfolio_policy, "enabled", False)
        and not portfolio_policy_load_failed
    )
    policy_blocks_entries = portfolio_policy_load_failed or (
        portfolio_policy is not None and not bool(getattr(portfolio_policy, "enabled", False))
    )
    policy_block_reason = (
        PORTFOLIO_AUTO_POLICY_UNAVAILABLE
        if portfolio_policy_load_failed
        else PORTFOLIO_AUTO_POLICY_DISABLED
    )
    from bolsa_application.portfolio_buy_period_budget import (  # noqa: PLC0415
        BuyPeriodBudgetSnapshot,
        buy_period_budget_reason,
        period_caps_active,
    )

    # Cupos: unmeasured fail-closed temprano; techo duro spent+notional por candidata
    # tras el sizing, descontando las ya aprobadas en este tick.
    period_budget_unmeasured = bool(
        policy_enabled
        and period_caps_active(portfolio_policy)
        and (
            buy_period_budget is None
            or bool(getattr(buy_period_budget, "unmeasured", False))
        )
    )
    period_budget_base_day = float(
        getattr(buy_period_budget, "day_spent", 0.0) or 0.0
    ) if buy_period_budget is not None and not period_budget_unmeasured else 0.0
    period_budget_base_week = float(
        getattr(buy_period_budget, "week_spent", 0.0) or 0.0
    ) if buy_period_budget is not None and not period_budget_unmeasured else 0.0
    approved_period_notional = 0.0
    feedback_mode = str(getattr(portfolio_policy, "feedback_mode", "governed") or "governed")
    feedback_active = bool(
        portfolio_feedback is not None
        and not portfolio_feedback_load_failed
        and feedback_mode != "off"
    )
    feedback_blocks_entries = bool(portfolio_feedback_load_failed)
    # B-5 — los HOLD con motivo de la ACTIVE se declaran APARTE del embudo: no compiten, no
    # se rankean y no consumen presupuesto. Se calculan sobre las señales del tick (incluidas
    # las que no son BUY) antes de que el pipeline filtre las de entrada.
    hold_declarations = active_strategy_holds(signals)
    declared_regime = cfg.regime_override if cfg.regime_override is not None else regime
    resolved_regime = _coerce_operational_regime(declared_regime)
    symbol_regimes: dict[str, str] | None = (
        None
        if regime_by_symbol is None
        else {str(symbol): str(label or "") for symbol, label in regime_by_symbol.items()}
    )
    # ADR-047 §2.1 (paso 1): un hecho MACRO de riesgo (``risk_off``/``crisis``) sigue siendo
    # un veto GLOBAL. ``_coerce_operational_regime`` lo colapsa a ``UNKNOWN``, de modo que
    # sin esta guarda un mapa por símbolo podría aprobar una entrada con el macro apagado.
    macro_veto = str(declared_regime or "").strip().upper() in _MACRO_ENTRY_VETO

    def _entry_regime(instrument_id: str | None) -> str:
        """Régimen que veta la entrada de UN instrumento (ADR-047)."""
        if macro_veto:
            return "RISK_OFF"
        if symbol_regimes is None:
            return resolved_regime
        return _coerce_operational_regime(symbol_regimes.get(str(instrument_id or "")))

    entry_signals = [s for s in signals if str(s.action).upper() == "BUY"]
    # Una candidata por CLAVE, elegida de forma determinista. El antiguo ``setdefault``
    # hacía ganar "la primera que llegue", y el orden de entrada lo fija el proveedor de
    # señales (no es contractual): dos ticks con el mismo conjunto podían aprobar
    # instrumentos distintos. ``_dedupe_candidates`` elige por clave canónica.
    #
    # V2.47 — la clave es el instrumento por defecto; con ``allow_distinct_strategies``
    # pasa a ``instrumento#versión`` para que dos estrategias distintas del mismo símbolo
    # compitan en la cartera. Y la política deja de ser SILENCIOSA: cada candidata superada
    # se journaliza con ambos ``signal_id`` y ``strategy_version``.
    deduped, superseded_pairs = _dedupe_candidates(
        entry_signals, allow_distinct_strategies=cfg.allow_distinct_strategies
    )
    entry_signals = sorted(deduped.values(), key=canonical_candidate_key)
    superseded_entries: list[DecisionJournalEntryRecord] = [
        _superseded_candidate_entry(superada, ganadora, actor=actor, as_of=as_of)
        for superada, ganadora in superseded_pairs
    ]

    # Identidad y frescura ANTES del rankeo: no se rankea ni se le asigna presupuesto a
    # una oportunidad que ya se emitió en esta barra, que ha caducado o que no tiene
    # identidad verificable (V2.40.1: sin identidad no hay idempotencia ni auditoría).
    consumed = {str(x).strip() for x in consumed_signal_ids if str(x).strip()}
    blocked: list[DecisionJournalEntryRecord] = []
    blocked_opportunities: list[OpportunityRow] = []
    eligible: list[V2Signal] = []
    for candidate in entry_signals:
        reason = _signal_rejection(candidate, consumed=consumed, as_of=as_of)
        if reason is None:
            eligible.append(candidate)
        else:
            blocked.append(
                _rejected_signal_entry(candidate, reason, actor=actor, as_of=as_of)
            )
            # V2.45/AUTO-5 — el descarte pre-rankeo también es un estado FINAL del embudo:
            # ``signal_stale`` es EXPIRADA (la señal caducó), el resto son rechazos. Un
            # descarte sin motivo tipificado dejaría el embudo abierto.
            blocked_opportunities.append(
                _opportunity_row(
                    candidate,
                    status=(
                        OPPORTUNITY_EXPIRED if reason == SIGNAL_STALE else OPPORTUNITY_REJECTED
                    ),
                    reason=reason,
                )
            )
    entry_signals = eligible

    # V2.48/AUTO-8 — Adaptive: la ROTACIÓN pausa estrategias ANTES del ranking. Una
    # candidata de una estrategia pausada se descarta con su motivo REAL
    # (``adaptive_strategy_paused``) y la razón de la pausa en el detalle; no compite, no
    # se rankea y no consume presupuesto. Con el flag OFF ``adaptive`` es ``None`` y nada
    # de esto se ejecuta (byte-idéntico).
    adaptive_paused: list[DecisionJournalEntryRecord] = []
    adaptive_paused_opportunities: list[OpportunityRow] = []
    if adaptive is not None:
        kept: list[V2Signal] = []
        for candidate in entry_signals:
            version = str(candidate.strategy_version or "")
            if adaptive.is_paused(version):
                adaptive_paused.append(
                    _rejected_signal_entry(
                        candidate,
                        ADAPTIVE_STRATEGY_PAUSED,
                        actor=actor,
                        as_of=as_of,
                        detail={
                            "adaptiveReason": adaptive.rotation.reason_for(version),
                            "adaptive": adaptive.as_dict(),
                            # Evidencia (decisiva, muestra, expectancy, PF, WR, régimen) que
                            # sustentó la pausa: el operador no solo ve QUÉ se pausó, sino
                            # POR QUÉ con los números que lo decidieron.
                            "adaptiveEvidence": adaptive.evidence_for(version),
                        },
                    )
                )
                adaptive_paused_opportunities.append(
                    _opportunity_row(
                        candidate,
                        status=OPPORTUNITY_REJECTED,
                        reason=ADAPTIVE_STRATEGY_PAUSED,
                    )
                )
            else:
                kept.append(candidate)
        entry_signals = kept

    # La clave de candidata identifica la oportunidad en ranking y cartera (con el dedupe
    # histórico es el instrumento: el pipeline es byte-idéntico).
    keys_by_signal = {
        id(signal): candidate_key(
            signal, allow_distinct_strategies=cfg.allow_distinct_strategies
        )
        for signal in entry_signals
    }
    def _key_of(signal: V2Signal) -> str:
        """Clave de candidata de una señal del tick (estable dentro del tick)."""
        cached = keys_by_signal.get(id(signal))
        if cached is not None:
            return cached
        return candidate_key(signal, allow_distinct_strategies=cfg.allow_distinct_strategies)

    def _proposal_for(signal: V2Signal) -> Mapping[str, Any] | None:
        """Propuesta del parte ESTUDIO para este instrumento (ya validada; ``None`` si no).

        El mapa lo construye :mod:`bolsa_application.estudio_daily_proposals` con AMBAS
        claves (id y símbolo) apuntando a la MISMA propuesta: aquí no se busca «algo
        parecido» ni se atribuye por coincidencia de ticker.
        """
        if not daily_proposals:
            return None
        for key in (signal.instrument_id, str(signal.instrument_id or "").strip().upper()):
            row = daily_proposals.get(key)
            if isinstance(row, Mapping):
                return row
        return None

    def _components_of(signal: V2Signal) -> Mapping[str, float | None] | None:
        """Evidencia LAB del campeón para este instrumento (``None`` si no se aporta)."""
        if evidence is None:
            return None
        return evidence.get(signal.instrument_id)

    scored: list[OpportunityScore] = [
        _score_from_signal(s, key=_key_of(s), components=_components_of(s))
        for s in entry_signals
    ]
    ranked = rank_opportunities(scored)
    diversify_pref_applied = False
    if policy_enabled:
        open_ids = _open_instrument_ids(snapshot)
        min_names = int(getattr(portfolio_policy, "min_names_target", 0) or 0)
        ranked, diversify_pref_applied = _prefer_new_names_for_diversify(
            ranked, open_ids=open_ids, min_names_target=min_names
        )
    top = select_top_opportunities(ranked, top_n=cfg.top_n, require_measured=True)
    score_by_candidate = {s.instrument_id: s for s in top}

    # V2.40.4 — TOP_N es un TOPE DE EVALUACIÓN, no una prioridad. Solo el TOP se decide
    # contra la cartera; una candidata fuera del TOP **no se evalúa** y por tanto NO
    # puede llevar un motivo de decisión (``edge_below_threshold`` sería FALSO: su score
    # es válido, simplemente no compitió). Se journaliza con ``TOP_N_EXCLUDED`` y su
    # score/rank reales, de modo que el motivo del no-trade es el verdadero y el ranking
    # completo queda auditable. ``approved <= top_n`` es invariante de esta función.
    ordered: list[V2Signal] = []
    for score in top:
        signal = deduped.get(score.instrument_id)
        if signal is not None:
            ordered.append(signal)
    excluded: list[DecisionJournalEntryRecord] = [
        _rejected_signal_entry(
            deduped[score.instrument_id],
            # W-159-4 (Hueco A): "no medía nada" y "no entró en el TOP" son motivos
            # distintos. Antes ambos se declaraban ``top_n_excluded`` y el día no podía
            # distinguir una candidata sin economía de una que perdió el ranking.
            OPPORTUNITY_UNSCORED if not score.scored else TOP_N_EXCLUDED,
            actor=actor,
            as_of=as_of,
            score=score,
        )
        for score in ranked
        if score.instrument_id not in score_by_candidate and score.instrument_id in deduped
    ]
    # V2.45/AUTO-5 — las candidatas del ranking que NO entraron en el TOP son rechazadas
    # con su motivo REAL (``top_n_excluded``), nunca con uno ajeno.
    excluded_opportunities: list[OpportunityRow] = [
        _opportunity_row(
            deduped[score.instrument_id],
            status=OPPORTUNITY_REJECTED,
            reason=OPPORTUNITY_UNSCORED if not score.scored else TOP_N_EXCLUDED,
        )
        for score in ranked
        if score.instrument_id not in score_by_candidate and score.instrument_id in deduped
    ]

    packages: dict[str, DecisionPackage] = {}
    decisions: list[PortfolioDecision] = []
    journal: list[DecisionJournalEntryRecord] = []
    # V2.44/AUTO-4 — el ranking deja de ser la decisión. Con el flag ON, el TOP N es el
    # CONJUNTO CANDIDATO y la combinación la elige la cartera por valor esperado sujeto a
    # restricciones duras. Con el flag OFF nada de esto se ejecuta y el payload del tick
    # es byte-idéntico al histórico (``optimizer`` queda ``None``).
    optimizer_decision: OptimizerDecision | None = None
    # V2.47 — economía por CLAVE de candidata, medida una sola vez por el optimizador.
    expected_by_candidate: dict[str, ExpectedValue] = {}
    optimizer_excluded: list[DecisionJournalEntryRecord] = []
    optimizer_opportunities: list[OpportunityRow] = []
    if (
        cfg.optimizer_enabled
        and ordered
        and not policy_blocks_entries
        and not feedback_blocks_entries
    ):
        optimizer_decision, optimizer_candidates = _optimize_candidate_set(
            ordered,
            snapshot=snapshot,
            cfg=cfg,
            regime_for=_entry_regime,
            # La parada DURA es del tick (no de la candidata) y es el único veto que el
            # optimizador puede aplicar como restricción de conjunto. Los vetos por
            # candidata del gobernador (EXIT_ONLY, listón de edge) siguen aplicándose
            # íntegros en el bucle de decisión de abajo: el optimizador no los sustituye.
            governor_blocks_new_risk=halted,
            portfolio_policy=portfolio_policy if policy_enabled else None,
        )
        if optimizer_decision.decided:
            chosen = set(optimizer_decision.selected)
            reason_by_id = optimizer_decision.reasons_by_instrument()
            # El optimizador decide sobre CLAVES de candidata (con el dedupe histórico son
            # el instrumento; con ``allow_distinct_strategies`` distinguen versión).
            by_id = {_key_of(s): s for s in ordered}
            # Las candidatas del TOP que la combinación NO eligió se declaran con su
            # motivo REAL (infeasibilidad concreta o ``optimizer_not_selected``); nunca
            # con ``edge_below_threshold``, que sería falso: su score es válido.
            optimizer_excluded = [
                _rejected_signal_entry(
                    signal,
                    reason_by_id.get(_key_of(signal), OPTIMIZER_NOT_SELECTED),
                    actor=actor,
                    as_of=as_of,
                    score=score_by_candidate.get(_key_of(signal)),
                )
                for signal in ordered
                if _key_of(signal) not in chosen
            ]
            # V2.45/AUTO-5 — la candidata del conjunto que la cartera NO eligió es un
            # rechazo con su motivo REAL (infeasibilidad concreta o ``optimizer_not_selected``).
            optimizer_opportunities = [
                _opportunity_row(
                    signal,
                    status=OPPORTUNITY_REJECTED,
                    reason=reason_by_id.get(_key_of(signal), OPTIMIZER_NOT_SELECTED),
                )
                for signal in ordered
                if _key_of(signal) not in chosen
            ]
            # El orden de evaluación pasa a ser el de la combinación elegida (determinista
            # por construcción), no el del ranking.
            ordered = [by_id[i] for i in optimizer_decision.selected if i in by_id]
        # V2.47 — la economía medida del conjunto candidato, indexada por la MISMA clave
        # con la que el tick decide. El journal la publica para la candidata aprobada sin
        # recalcular nada (una sola medición por candidata y tick).
        expected_by_candidate = {
            candidate.instrument_id: candidate.expected_value
            for candidate in optimizer_candidates
        }
        # Si el optimizador NO llegó a decidir (tope de combinatoria), el tick cae al
        # camino del ranking sin inventar nada y ``optimizer_decision`` lleva el motivo.

    # ── Asignador v1 (Fase 1 · ADR-057 §7) ────────────────────────────────────
    # Con política v2 habilitada, el reparto FIFO se sustituye por un reparto conjunto
    # determinista en céntimos exactos: una sola instantánea de cartera, pesos objetivo
    # basados en ``D_t``, riesgo por operación y presupuesto global sobre ``C_ref``.
    portfolio_plan: Any | None = None
    allocator_notional_by_key: dict[str, float] = {}
    allocator_veto_by_key: dict[str, str] = {}
    portfolio_limits: Any | None = None
    portfolio_detail_base: dict[str, Any] | None = None
    if policy_enabled and ordered and not feedback_blocks_entries:
        from bolsa_application.portfolio_allocator import (  # noqa: PLC0415
            AllocatorCandidate,
            AllocatorPolicyParams,
            AllocatorSnapshot,
            run_allocator_v1,
        )
        from bolsa_application.portfolio_capital import (  # noqa: PLC0415
            compute_effective_limits,
        )

        equity_raw = _finite_or_none(getattr(snapshot, "equity", None))
        equity_t = float(equity_raw) if equity_raw is not None else 0.0
        positions = tuple(getattr(snapshot, "positions", ()) or ())
        exposures: dict[str, float] = {}
        sector_exposures: dict[str, float] = {}
        for pos in positions:
            iid = getattr(pos, "instrument_id", None) or getattr(pos, "symbol", None)
            if not iid:
                continue
            mv = _finite_or_none(getattr(pos, "market_value", None)) or 0.0
            if mv <= 0.0:
                continue
            sid = str(iid)
            exposures[sid] = exposures.get(sid, 0.0) + float(mv)
            sec = str(getattr(pos, "sector", None) or "")
            if sec:
                sector_exposures[sec] = sector_exposures.get(sec, 0.0) + float(mv)
        exposure_breakdown = getattr(snapshot, "exposure", None)
        if exposure_breakdown is not None and equity_t > 0:
            if not exposures:
                for iid, pct in (
                    getattr(exposure_breakdown, "by_asset", {}) or {}
                ).items():
                    val = _finite_or_none(pct)
                    if val is not None and val > 0:
                        exposures[str(iid)] = float(val) / 100.0 * equity_t
            if not sector_exposures:
                for sec, pct in (
                    getattr(exposure_breakdown, "by_sector", {}) or {}
                ).items():
                    val = _finite_or_none(pct)
                    if val is not None and val > 0:
                        sector_exposures[str(sec)] = float(val) / 100.0 * equity_t
        gross_t = float(sum(exposures.values()))
        if gross_t <= 0.0 and exposure_breakdown is not None and equity_t > 0:
            total_pct = _finite_or_none(
                getattr(exposure_breakdown, "total_pct", None)
            )
            if total_pct is not None and total_pct > 0:
                gross_t = total_pct / 100.0 * equity_t
        try:
            portfolio_limits = compute_effective_limits(
                portfolio_policy,
                equity_t=equity_t,
                realized_net_profit=float(realized_net_profit or 0.0),
                gross_t=gross_t,
                prev_reinvest_active=bool(prev_reinvest_active),
            )
        except ValueError:
            portfolio_limits = None
            for signal in ordered:
                allocator_veto_by_key[_key_of(signal)] = "capital_unmeasured"
        if portfolio_limits is not None:
            policy_params = AllocatorPolicyParams(
                version=int(getattr(portfolio_policy, "version", 1) or 1),
                target_positions=int(
                    getattr(portfolio_policy, "target_positions", 6) or 6
                ),
                max_open_positions=int(
                    getattr(portfolio_policy, "max_open_positions", 10) or 10
                ),
                buy_notional_min=float(
                    getattr(portfolio_policy, "buy_notional_min", 100.0)
                ),
                buy_notional_max=float(
                    getattr(portfolio_policy, "buy_notional_max", 5_000.0)
                ),
                max_single_name_pct=float(
                    getattr(portfolio_policy, "max_single_name_pct", 20.0)
                ),
                max_sector_exposure_pct=float(
                    getattr(portfolio_policy, "max_sector_exposure_pct", 40.0)
                ),
                max_risk_per_trade=float(portfolio_limits.max_risk_per_trade),
                max_pairwise_correlation=float(
                    getattr(portfolio_policy, "max_pairwise_correlation", 0.80)
                ),
                correlation_lookback_days=int(
                    getattr(portfolio_policy, "correlation_lookback_days", 60) or 60
                ),
                correlation_min_observations=int(
                    getattr(portfolio_policy, "correlation_min_observations", 40) or 40
                ),
                correlation_cluster_threshold=float(
                    getattr(portfolio_policy, "correlation_cluster_threshold", 0.60)
                ),
                max_correlation_cluster_exposure_pct=float(
                    getattr(
                        portfolio_policy,
                        "max_correlation_cluster_exposure_pct",
                        40.0,
                    )
                ),
            )
            cash_prop = _finite_or_none(getattr(snapshot, "available_cash", None))
            cash_base = float(cash_prop) if cash_prop is not None else 0.0
            reserve_min = float(
                getattr(portfolio_policy, "cash_reserve_min", 0.0) or 0.0
            )
            cash_available_buy = max(0.0, cash_base - reserve_min)
            risk_used_raw = _finite_or_none(getattr(snapshot, "risk_used", None)) or 0.0
            pending_risk_raw = (
                _finite_or_none(getattr(snapshot, "pending_risk", None)) or 0.0
            )
            risk_remaining = max(
                0.0,
                float(portfolio_limits.risk_budget)
                - float(risk_used_raw)
                - float(pending_risk_raw),
            )
            day_remaining: float | None = None
            week_remaining: float | None = None
            alloc_snapshot = AllocatorSnapshot(
                c_ref=float(portfolio_limits.c_ref),
                d_t=float(portfolio_limits.d_t),
                cash_available_buy=cash_available_buy,
                gross_t=gross_t,
                gross_cap=float(portfolio_limits.gross_cap),
                risk_remaining=risk_remaining,
                exposures=exposures,
                sector_exposures=sector_exposures,
                open_positions_count=len(positions),
                period_day_remaining=day_remaining,
                period_week_remaining=week_remaining,
                pending_sale_cash=float(pending_sale_cash or 0.0),
                data_version=str(as_of or ""),
                risk_used=float(risk_used_raw),
            )
            alloc_candidates: list[Any] = []
            for signal in ordered:
                alloc_atr = signal.atr
                if (
                    alloc_atr is None
                    and signal.price > 0
                    and not cfg.atr_required
                ):
                    alloc_atr = signal.price * cfg.atr_pct_fallback
                exec_raw = signal.execution_price
                if (
                    exec_raw is not None
                    and math.isfinite(exec_raw)
                    and exec_raw > 0
                ):
                    alloc_price = float(exec_raw)
                else:
                    alloc_price = float(signal.price or 0.0)
                stop_pct = (
                    float(alloc_atr) * float(cfg.atr_multiplier) / alloc_price
                    if (
                        alloc_atr is not None
                        and float(alloc_atr) > 0
                        and alloc_price > 0
                    )
                    else 0.0
                )
                ctx = _context_for_signal(signal)
                alloc_sector = str(
                    getattr(ctx, "sector", None) or signal.sector or ""
                )
                alloc_candidates.append(
                    AllocatorCandidate(
                        instrument_id=_key_of(signal),
                        strategy_key=str(
                            signal.strategy_preset_key
                            or signal.strategy_definition_id
                            or signal.strategy_version
                            or "unversioned"
                        ),
                        strategy_version=str(signal.strategy_version or "unversioned"),
                        signal_id=str(
                            signal.signal_id
                            or f"{signal.instrument_id}:{as_of}"
                        ),
                        price=alloc_price,
                        stop_distance_pct=stop_pct,
                        sector=alloc_sector,
                        expected_edge_bps=(
                            float(signal.edge) * 10_000.0
                            if signal.edge is not None
                            else None
                        ),
                    )
                )
            portfolio_plan = run_allocator_v1(
                snapshot=alloc_snapshot,
                policy=policy_params,
                candidates=alloc_candidates,
                correlation_series=correlation_series,
                enforce_correlation=correlation_series is not None,
                as_of=as_of or None,
            )
            allocator_notional_by_key = {
                order.instrument_id: order.notional
                for order in portfolio_plan.buy_orders
            }
            for veto in portfolio_plan.vetoes:
                allocator_veto_by_key[veto.instrument_id] = veto.reason
            portfolio_detail_base = {
                "orderMode": portfolio_plan.order_mode,
                "policyVersion": portfolio_plan.policy_version,
                "inputHash": portfolio_plan.input_hash,
                "allocationTrace": [
                    step.to_dict() for step in portfolio_plan.allocation_trace
                ],
                "capital": {
                    "cRef": float(portfolio_limits.c_ref),
                    "dT": float(portfolio_limits.d_t),
                    "rT": float(portfolio_limits.r_t),
                    "reinvestActive": bool(portfolio_limits.reinvest_active),
                    "newExposureFrozen": bool(
                        portfolio_limits.new_exposure_frozen
                    ),
                },
            }
        else:
            portfolio_detail_base = {
                "orderMode": "priority_not_normalized",
                "policyVersion": int(getattr(portfolio_policy, "version", 1) or 1),
                "inputHash": "",
                "allocationTrace": [],
                "capital": {"unmeasured": True},
            }
    elif portfolio_policy is not None and policy_enabled:
        portfolio_detail_base = {
            "orderMode": "priority_not_normalized",
            "policyVersion": int(getattr(portfolio_policy, "version", 1) or 1),
            "inputHash": "",
            "allocationTrace": [],
        }

    # V2.43/AUTO-3 — el gobernador se consulta SOLO si el flag está ON. La política se
    # resuelve UNA vez por tick; la lectura se resuelve por candidata porque las bandas de
    # volatilidad (ATR de la señal) y liquidez (su ``TradeContext``) son datos suyos.
    governor_policy = cfg.governor_policy()
    governor_states: list[tuple[str, str]] = []
    # V2.47 — ciclo financiero por candidata evaluada (``símbolo → cycle_id``), para que
    # el plan del tick lo publique y el worker lo propague a la posición durable.
    cycles: list[tuple[str, str]] = []
    tick_drawdown_pct = getattr(snapshot, "drawdown_pct", None)
    # AUTO-1 — libro de reservas del tick. Cada aprobación RESERVA con identidad y la
    # candidata siguiente decide contra las reservas VIVAS (capital, riesgo, exposición y
    # sector ya comprometidos). Es el sustituto explícito de la lista local ``committed``:
    # mismo freno intra-tick, pero auditable, reversible y reproducible.
    ledger = ReservationLedger(
        account_id=str(getattr(snapshot, "account_id", "") or ""), tick_id=as_of
    )

    decision_keys: list[str] = []
    for signal in ordered:
        signal_key = _key_of(signal)
        entry_score = score_by_candidate.get(signal_key)
        atr = signal.atr
        # R1 — solo un ATR MEDIDO puede servir de tolerancia. El sintético (2 % del precio)
        # no es una medición de volatilidad (R5 de la auditoría): usarlo como múltiplo
        # convertiría el fallback en un umbral disfrazado de «1 ATR».
        atr_measured = atr is not None
        if atr is None and signal.price > 0 and not cfg.atr_required:
            # E2: con ``AUTO_ENGINE_SIM_V2_ATR_REQUIRED`` el sintético NO entra. La
            # reserva sigue existiendo para el régimen histórico (flag OFF), pero cuando
            # la política exige precisión de riesgo un ``None`` se queda ``None`` y el
            # candidato cae por el camino normal de NO ENTRY.
            atr = signal.price * cfg.atr_pct_fallback
        # Foto de trabajo: base + lo YA reservado en este tick (riesgo, capital y
        # exposición). Cada candidato se evalúa contra la foto reservada, no contra la
        # foto inicial: A → reserva → B → reserva → C.
        working_snapshot = _working_snapshot(snapshot, ledger)
        signal_ctx = _context_for_signal(signal)
        governor: OperationalAssessment | None = None
        # V2.44: la parada DURA es INDEPENDIENTE del flag del gobernador. Si ``halted``
        # está activo se evalúa la tabla aunque el gobernador esté OFF, porque un kill
        # switch no puede quedar desactivado por un flag de conveniencia.
        if cfg.governor_enabled or halted:
            governor = assess_from_measurements(
                operational_regime=resolved_regime,
                drawdown_pct=tick_drawdown_pct,
                # Un drawdown publicado es una medición COMPLETA por contrato; su
                # ausencia es UNKNOWN (nunca 0).
                drawdown_measurement=(
                    MEASUREMENT_COMPLETE if tick_drawdown_pct is not None else MEASUREMENT_UNKNOWN
                ),
                atr_known=atr is not None,
                liquidity_known=signal_ctx.liquidity_is_known,
                liquidity_notional=signal_ctx.liquidity_notional,
                policy=governor_policy,
                # V2.44: la parada DURA se pasa por fin. ``resolve_operational_state``
                # aceptaba ``halted`` desde el slice 1, pero ``plan_v2_tick`` nunca lo
                # pasaba: el kill switch era un parámetro muerto.
                halted=halted,
            )
            governor_states.append((signal.instrument_id, governor.state))
        # V2.47 — el ciclo se acuña UNA vez por candidata y viaja por TODA su cadena
        # (reserva durable + journal del tick), con la misma clave determinista que la
        # decisión para que dos workers converjan al mismo ciclo.
        account_id_value = str(getattr(snapshot, "account_id", "") or "")
        cycle_id = auto_cycle_id(account_id=account_id_value, signal=signal)
        # Fase 0 · ADR-054: política deshabilitada o ilegible ⇒ no hay nuevas entradas.
        if policy_blocks_entries:
            detail: dict[str, Any] | None = None
            if diversify_pref_applied:
                detail = {"diversifyPreferNewName": True, "code": DIVERSIFY_PREFER_NEW_NAME}
            rejected = _rejected_signal_entry(
                signal,
                policy_block_reason,
                actor=actor,
                as_of=as_of,
                score=entry_score,
                detail=detail,
            )
            journal.append(rejected)
            continue
        # Fase 2 slice A: feedback ilegible ⇒ fail-closed (no BUY).
        if feedback_blocks_entries:
            journal.append(
                _rejected_signal_entry(
                    signal,
                    PORTFOLIO_AUTO_FEEDBACK_UNAVAILABLE,
                    actor=actor,
                    as_of=as_of,
                    score=entry_score,
                )
            )
            continue
        definition_key = str(signal.strategy_definition_id or "").strip() or None
        strategy_key = str(signal.strategy_version or "").strip() or None
        if (
            feedback_active
            and portfolio_feedback is not None
            and entry_is_buy_frozen(
                portfolio_feedback,
                strategy_definition_id=definition_key,
                strategy_version=strategy_key,
                instrument_id=signal.instrument_id,
            )
        ):
            journal.append(
                _rejected_signal_entry(
                    signal,
                    PORTFOLIO_BUY_FROZEN,
                    actor=actor,
                    as_of=as_of,
                    score=entry_score,
                )
            )
            continue
        if period_budget_unmeasured:
            journal.append(
                _rejected_signal_entry(
                    signal,
                    PORTFOLIO_BUY_BUDGET_UNMEASURED,
                    actor=actor,
                    as_of=as_of,
                    score=entry_score,
                )
            )
            continue
        # V2.48/AUTO-8 — Adaptive: la ASIGNACIÓN estrecha el techo de riesgo por
        # estrategia. El multiplicador se aplica SOLO estrechando (``<= 1``) y SOLO sobre
        # el presupuesto por operación; el gobernador, los gates y el sizing siguen
        # intactos. Con el flag OFF ``adaptive`` es ``None`` y el config es el histórico.
        # Fase 0: con política enabled el sizing sale de PortfolioAutoPolicy.
        decision_config = _decision_config_for_tick(
            cfg, portfolio_policy=portfolio_policy, governor=governor
        )
        risk_adjust_factor = 1.0
        if adaptive is not None:
            multiplier = adaptive.risk_multiplier_for(str(signal.strategy_version or ""))
            if multiplier < 1.0:
                decision_config = replace(
                    decision_config, adaptive_risk_multiplier=multiplier
                )
                risk_adjust_factor *= max(0.0, float(multiplier))
        if feedback_active and portfolio_feedback is not None:
            weight = float(
                portfolio_feedback.weight_for(
                    definition_key,
                    strategy_key,
                    signal.instrument_id,
                )
            )
            if abs(weight - 1.0) > 1e-12:
                decision_config = replace(
                    decision_config, feedback_weight_multiplier=weight
                )
                risk_adjust_factor *= max(0.0, float(weight))
        allocated_notional = allocator_notional_by_key.get(signal_key)
        allocated_cap = allocated_notional
        if (
            policy_enabled
            and portfolio_plan is not None
            and allocated_notional is not None
            and decision_config.allocator is not None
        ):
            alloc_cfg = decision_config.allocator
            cap_value = float(allocated_notional) * risk_adjust_factor
            allocated_cap = cap_value
            if alloc_cfg.max_position_value is not None:
                cap_value = min(float(alloc_cfg.max_position_value), cap_value)
            alloc_updates: dict[str, Any] = {"max_position_value": cap_value}
            # El techo de riesgo por operación se calcula sobre ``C_ref``, no sobre la
            # equity viva: se reescala el porcentaje que el motor aplicará a la equity.
            eq_for_risk = _finite_or_none(getattr(snapshot, "equity", None))
            if (
                portfolio_limits is not None
                and alloc_cfg.max_risk_per_trade_pct is not None
                and eq_for_risk is not None
                and float(eq_for_risk) > 0.0
            ):
                alloc_updates["max_risk_per_trade_pct"] = (
                    float(alloc_cfg.max_risk_per_trade_pct)
                    * float(portfolio_limits.c_ref)
                    / float(eq_for_risk)
                )
            decision_config = replace(
                decision_config,
                allocator=replace(alloc_cfg, **alloc_updates),
            )
        # Handoff ESTUDIO → AUTO: la propuesta del parte manda en la IDENTIDAD del plan y
        # en la geometría publicada. Sin propuesta el camino es el histórico (Δ = 0).
        proposal = _proposal_for(signal)
        entry_price = signal.price if signal.price > 0 else None
        # R1: el fill ocurre a ``execution_price`` (``open(B)``), no a ``price``
        # (``close(B-1)``). Con ejecución declarada, el sizing y la geometría (stop, T1, T2) se
        # anclan a ella: el riesgo por acción que se presupuesta es el que se asume. Sin
        # ejecución declarada (hermético) el tick es el histórico (Δ = 0).
        exec_px = signal.execution_price
        exec_known = exec_px is not None and math.isfinite(exec_px) and exec_px > 0
        if exec_known and entry_price is not None:
            assert exec_px is not None
            entry_price = exec_px
        entry_gap_conflict = bool(
            exec_known
            and signal.price > 0
            # R1 — la tolerancia se mide en ATR REAL. Sin medición no hay con qué comparar:
            # el hueco no se veta (Δ = 0), igual que cuando falta ``execution_price``.
            and atr_measured
            and atr is not None
            and atr > 0
            and cfg.max_entry_gap_atr > 0
            and abs(cast("float", exec_px) - signal.price) > cfg.max_entry_gap_atr * atr
        )
        # Geometría PUBLICADA por el parte (entrada/stop/objetivo). Solo se aporta cuando
        # la propuesta se ADOPTA: sin propuesta ``stop_price``/``target_price`` son
        # ``None`` —exactamente el valor por defecto histórico— y el motor deriva ambos
        # del ATR. Pasar siempre el ``target_price`` de la señal cambiaría ``target1`` y
        # con él la coherencia ``target1 < target2`` (``plan_invalid``) de decisiones que
        # nada tienen que ver con el parte.
        stop_price: float | None = None
        target_price: float | None = None
        # D-1 (auditoría 2) — la geometría del parte se contrasta con el precio VIVO antes
        # de adoptarla. ``select_adoptable`` certifica identidad y frescura, no que el plan
        # siga siendo ejecutable hoy: con el mercado en/por debajo del stop publicado la
        # posición nacía con el stop encima (cierre en el primer tick) y con el precio muy
        # por encima de la entrada el riesgo real por acción no era el presupuestado. La
        # orden se ejecuta al precio VIVO, así que dimensionar con la entrada del parte sin
        # contrastarla es una atribución falsa.
        proposal_conflict: str | None = None
        proposal_price_detail: dict[str, Any] | None = None
        if proposal is not None:
            # D-1 — el contraste se hace contra el precio al que la orden se LIQUIDA: con
            # fuente real ``signal.price`` es la decisión (``close(B-1)``) y
            # ``execution_price`` la ejecución (``open(B)``). Contratar solo la decisión
            # dejaba pasar el fill que abre en/por debajo del stop publicado. Sin precio de
            # ejecución declarado se conserva el contraste histórico (Δ = 0).
            contrast_price = (
                signal.execution_price
                if signal.execution_price is not None
                else signal.price
            )
            proposal_conflict = proposal_price_conflict(
                proposal,
                market_price=contrast_price,
                direction=_ENTRY_DIRECTION,
            )
            if proposal_conflict is None:
                entry_price = _declared_number(proposal, "entry") or entry_price
                stop_price = _declared_number(proposal, "structuralStop")
                target_price = _declared_number(proposal, "target1")
            else:
                # El veto viaja con los números que lo decidieron (no con una etiqueta).
                # Los niveles se sanitizan: el detalle se persiste en el journal (JSONB) y
                # un ``NaN``/``inf`` crudo rompería el JSON. El MOTIVO ya declara el
                # problema (``geometry_not_finite``); el valor no representable no se cuela.
                proposal_price_detail = {
                    "code": proposal_conflict,
                    "marketPrice": (
                        signal.price
                        if math.isfinite(signal.price) and signal.price > 0
                        else None
                    ),
                    "entry": _json_safe_number(proposal, "entry"),
                    "structuralStop": _json_safe_number(proposal, "structuralStop"),
                    "target1": _json_safe_number(proposal, "target1"),
                    "tolerancePct": PROPOSAL_MAX_ENTRY_DIVERGENCE_PCT,
                }
                if (
                    signal.execution_price is not None
                    and math.isfinite(signal.execution_price)
                    and signal.execution_price != signal.price
                ):
                    # Solo cuando DIFIERE de la decisión: es el número que produjo el veto.
                    proposal_price_detail["executionPrice"] = signal.execution_price
        adopted_proposal = proposal if proposal_conflict is None else None
        decision = decide_portfolio(
            instrument_id=signal.instrument_id,
            direction=_ENTRY_DIRECTION,
            entry_price=entry_price,
            stop_price=stop_price,
            target_price=target_price,
            atr=atr,
            opportunity_score=entry_score,
            snapshot=working_snapshot,
            regime=_entry_regime(signal.instrument_id),
            trade_context=signal_ctx,
            config=decision_config,
            as_of=as_of,
            # AUTO-6: identidad determinista por (cuenta, señal) ⇒ la reserva derivada
            # (``RES-<decision_id>``) es un CLAIM atómico y dos workers concurrentes no
            # pueden comprometer el mismo capital dos veces.
            decision_id=entry_decision_id(
                account_id=account_id_value,
                signal=signal,
            ),
            # Handoff: la identidad del PLAN es la del parte cuando se adoptó. Es OTRA
            # identidad que la del claim, a propósito (la reserva no cambia de clave).
            plan_id=str((adopted_proposal or {}).get("planId") or ""),
        )
        if entry_gap_conflict and proposal_conflict is None:
            decision = replace(
                decision,
                approved=False,
                action="HOLD",
                reason_codes=cast(
                    "tuple[DecisionReasonCode, ...]", (ENTRY_GAP_EXCEEDED,)
                ),
                trade_plan=None,
                allocation=None,
                plan_violations=(),
            )
        if proposal_conflict is not None:
            # D-1 — veto ANTES de construir el paquete: una aprobación con el plan del
            # motor NO es adoptable cuando la geometría del parte no cuadra con el precio
            # vivo. Se anula también el ``trade_plan``/``allocation`` para que el seam
            # (``trade_plan_to_decision_package``) no emita propuesta ni se materialice
            # reserva: ningún camino aguas abajo puede ejecutar este plan.
            decision = replace(
                decision,
                approved=False,
                action="HOLD",
                reason_codes=cast(
                    "tuple[DecisionReasonCode, ...]", (PROPOSAL_PRICE_INVALID,)
                ),
                trade_plan=None,
                allocation=None,
                plan_violations=(),
            )
        allocator_veto = allocator_veto_by_key.get(signal_key)
        if policy_enabled and portfolio_plan is not None:
            if (
                allocator_veto is None
                and allocated_notional is None
                and signal_key not in allocator_notional_by_key
            ):
                allocator_veto = "allocation_unavailable"
            if (
                allocated_notional is not None
                and decision.approved
                and decision.allocation is not None
            ):
                # El importe final no puede superar el techo conjunto del Asignador v1.
                final_value = _finite_or_none(
                    decision.allocation.get("positionValue")
                )
                if (
                    final_value is not None
                    and allocated_cap is not None
                    and final_value > allocated_cap + 0.01
                ):
                    allocator_veto = "allocation_exceeds_plan"
            if allocator_veto is not None:
                decision = replace(
                    decision,
                    approved=False,
                    action="HOLD",
                    reason_codes=cast(
                        "tuple[DecisionReasonCode, ...]", (allocator_veto,)
                    ),
                    trade_plan=None,
                    allocation=None,
                    plan_violations=(),
                )
        candidate_period_notional = 0.0
        if (
            decision.approved
            and policy_enabled
            and period_caps_active(portfolio_policy)
            and not period_budget_unmeasured
        ):
            allocation = decision.allocation or {}
            candidate_period_notional = (
                _finite_or_none(allocation.get("positionValue")) or 0.0
            )
            if candidate_period_notional <= 0.0:
                qty = _finite_or_none(allocation.get("quantity")) or 0.0
                px = float(entry_price) if entry_price is not None else 0.0
                candidate_period_notional = max(0.0, qty * px)
            effective_snap = BuyPeriodBudgetSnapshot(
                day_spent=period_budget_base_day + approved_period_notional,
                week_spent=period_budget_base_week + approved_period_notional,
            )
            period_reason = buy_period_budget_reason(
                portfolio_policy,
                effective_snap,
                candidate_notional=candidate_period_notional,
            )
            if period_reason is not None:
                decision = replace(
                    decision,
                    approved=False,
                    action="HOLD",
                    reason_codes=cast(
                        "tuple[DecisionReasonCode, ...]", (period_reason,)
                    ),
                    trade_plan=None,
                    allocation=None,
                    plan_violations=(),
                )
                candidate_period_notional = 0.0
        decisions.append(decision)
        decision_keys.append(signal_key)
        package = trade_plan_to_decision_package(
            decision.trade_plan,
            source=(
                f"auto-2.0:{signal.strategy_version}"
                if signal.strategy_version
                else "auto-2.0"
            ),
            proposed_at=_stamp(as_of),
        )
        if package is not None:
            # V2.47 — con ``allow_distinct_strategies`` dos versiones distintas del mismo
            # instrumento pueden ganar la cartera, pero el libro del worker sostiene UNA
            # posición por instrumento: la segunda no es representable. Se declara
            # (fail-closed) ANTES de reservar capital, en vez de pisar la primera o emitir
            # dos entradas sobre el mismo símbolo.
            collision = (
                cfg.allow_distinct_strategies and signal.instrument_id in packages
            )
            # No existe aprobación sin reserva: la propuesta emitida se materializa en
            # reserva en el MISMO acto. Si la reserva no se puede construir (la cantidad
            # final no es reservable), la aprobación se DEGRADA a veto con su motivo en vez
            # de emitir una orden sin compromiso trazable.
            reservation = (
                None
                if collision
                else _reservation_for(
                    signal,
                    decision,
                    account_id=account_id_value,
                    tick_id=as_of,
                    created_at=as_of,
                    cycle_id=cycle_id,
                )
            )
            reserved = ledger.reserve(reservation) if reservation is not None else None
            if collision:
                decision = replace(
                    decision,
                    approved=False,
                    action="HOLD",
                    reason_codes=cast(
                        "tuple[DecisionReasonCode, ...]",
                        (SIGNAL_DISTINCT_STRATEGY_NOT_REPRESENTABLE,),
                    ),
                )
                decisions[-1] = decision
            elif reserved is None:
                decision = replace(
                    decision,
                    approved=False,
                    action="HOLD",
                    reason_codes=cast(
                        "tuple[DecisionReasonCode, ...]", (RESERVATION_FAILED,)
                    ),
                )
                decisions[-1] = decision
            else:
                packages[signal.instrument_id] = package
                # El ciclo solo se publica para la candidata REALMENTE aprobada: es el que
                # el worker propagará a la posición durable de ese instrumento.
                cycles.append((signal.instrument_id, cycle_id))
                if candidate_period_notional > 0.0:
                    approved_period_notional += candidate_period_notional
        journal.append(
            _journal_entry(
                decision,
                actor=actor,
                as_of=as_of,
                strategy_version=signal.strategy_version,
                # H1 — la identidad EXACTA de la estrategia aterriza en el payload durable.
                strategy_preset_key=signal.strategy_preset_key,
                # O-6 — procedencia de la feature y tamaño de la ventana evaluada.
                feature_source=signal.feature_source,
                signal_window_bars=signal.signal_window_bars,
                # B-1 — warmup medido del preset y origen de la ventana efectiva.
                warmup_bars=signal.warmup_bars,
                signal_window_source=signal.signal_window_source,
                # ADR-048 — estado ``gated`` del libro, con su procedencia.
                gated_state=signal.gated_state,
                cycle_id=cycle_id,
                # V2.88.99 — identidad de la oportunidad: la señal que la originó y el
                # ranking que la situó, para que ``SIGNAL``/``TOP_N`` sean demostrables
                # en la operación tomada (no sólo en los rechazos sin ciclo).
                signal_id=signal.signal_id,
                opportunity_id=auto_opportunity_id(signal=signal),
                score=entry_score,
                # La economía de la candidata APROBADA: la que midió el optimizador o, si
                # no corrió, la de su propia geometría. Un rechazo no publica economía.
                expected_value=(
                    expected_by_candidate.get(signal_key)
                    or _expected_value_for_decision(signal, decision, cfg)
                )
                if decision.approved
                else None,
                adaptive=adaptive,
                market_regime=resolved_regime,
                entry_regime_scope=(
                    None if symbol_regimes is None else "per_symbol"
                ),
                # Handoff ESTUDIO → AUTO: la propuesta adoptada viaja con la decisión para
                # que la cadena pueda demostrar la igualdad EXACTA de identidades (y su
                # ausencia cuando no la hubo). Se omite si no hay propuesta.
                daily_proposal=proposal,
                # D-1 — si la propuesta NO se adoptó por precio, el journal lleva el
                # motivo y los números que lo decidieron (mercado, entrada, stop, target).
                proposal_price_conflict_detail=proposal_price_detail,
                portfolio_policy_detail=(
                    {
                        **portfolio_detail_base,
                        "allocation": {
                            "notional": allocator_notional_by_key.get(signal_key),
                            "veto": allocator_veto_by_key.get(signal_key),
                        },
                    }
                    if portfolio_detail_base is not None
                    else None
                ),
            )
        )

    # V2.45/AUTO-5 — embudo del tick: una fila por candidata vista, con su estado FINAL.
    # ``seen_signals`` se mide sobre el conjunto deduplicado (lo que de verdad compitió) y
    # es INDEPENDIENTE de las filas: si una candidata no termina en ninguna fila, el
    # agregado del día lo declara (``funnel_seen_mismatch``) en vez de perderla en silencio.
    evaluated_opportunities: list[OpportunityRow] = []
    for decision, key in zip(decisions, decision_keys, strict=True):
        candidate_signal = deduped.get(key)
        if decision.approved:
            evaluated_opportunities.append(
                _opportunity_row(candidate_signal, status=OPPORTUNITY_TRADED)
            )
        else:
            evaluated_opportunities.append(
                _opportunity_row(
                    candidate_signal,
                    status=OPPORTUNITY_REJECTED,
                    reason=(
                        str(decision.reason_codes[0])
                        if decision.reason_codes
                        else "hold_no_op"
                    ),
                )
            )

    return V2TickPlan(
        entry_packages=packages,
        decisions=tuple(decisions),
        ranked=tuple(ranked),
        journal_entries=tuple(
            (
                *superseded_entries,
                *adaptive_paused,
                *blocked,
                *excluded,
                *optimizer_excluded,
                *journal,
            )
        ),
        regime=resolved_regime,
        as_of=as_of,
        reservations=ledger.live(),
        risk_state=_risk_state_for(snapshot, ledger),
        governor_states=tuple(governor_states),
        optimizer=optimizer_decision,
        opportunities=tuple(
            (
                *adaptive_paused_opportunities,
                *blocked_opportunities,
                *excluded_opportunities,
                *optimizer_opportunities,
                *evaluated_opportunities,
            )
        ),
        seen_signals=len(deduped),
        cycles=tuple(cycles),
        adaptive=adaptive,
        active_strategy_holds=hold_declarations,
    )


def plan_v2_position_decision(
    position: PositionState | None,
    *,
    mark_price: float,
    regime: str | None = None,
    thesis_invalid: bool = False,
    portfolio_recon_status: str | None = None,
    expires_at: str | None = None,
    now: str | None = None,
    exit_template: str | None = None,
    trail_hint: bool = False,
    trail_stop: float | None = None,
    at: str | None = None,
    manual: bool = False,
    portfolio_risk: bool = False,
    risk_regime: str | None = None,
    drawdown_band: str | None = None,
    operational_state: str | None = None,
) -> PositionManagerResult | None:
    """Decisión de gestión de una posición abierta vía ``PositionManager``.

    Devuelve ``None`` si no hay posición gestionable. La intención (hold/reduce/sell)
    la consume el worker por el MISMO spine de settlement (nunca un atajo).

    AUTO-1A: colapsa también los skips (mark rechazado / decisión no construible). El
    worker con journal usa ``plan_v2_position_outcome`` para distinguirlos.
    """
    outcome = plan_v2_position_outcome(
        position,
        mark_price=mark_price,
        regime=regime,
        thesis_invalid=thesis_invalid,
        portfolio_recon_status=portfolio_recon_status,
        expires_at=expires_at,
        now=now,
        exit_template=exit_template,
        trail_hint=trail_hint,
        trail_stop=trail_stop,
        at=at,
        manual=manual,
        portfolio_risk=portfolio_risk,
        risk_regime=risk_regime,
        drawdown_band=drawdown_band,
        operational_state=operational_state,
    )
    return outcome if isinstance(outcome, PositionManagerResult) else None


def plan_v2_position_outcome(
    position: PositionState | None,
    *,
    mark_price: float,
    regime: str | None = None,
    thesis_invalid: bool = False,
    portfolio_recon_status: str | None = None,
    expires_at: str | None = None,
    now: str | None = None,
    exit_template: str | None = None,
    trail_hint: bool = False,
    trail_stop: float | None = None,
    at: str | None = None,
    manual: bool = False,
    portfolio_risk: bool = False,
    risk_regime: str | None = None,
    drawdown_band: str | None = None,
    operational_state: str | None = None,
    bar_low: float | None = None,
    bar_high: float | None = None,
) -> PositionManagerResult | PositionManagerSkip | None:
    """AUTO-1A — como ``plan_v2_position_decision`` pero conservando el motivo del skip.

    El worker journaliza ``mark_rejected`` / ``decision_unavailable`` en vez de dejar el
    tick mudo: la posición sigue viva y sin gestión, y eso es un estado operativo.

    AUTO-2: acepta y propaga ``trail_hint``/``trail_stop`` (el ratchet de stop en R). Sin
    esto, ``manage_position_outcome`` usaba los defaults ``False``/``None`` y el
    ``stop_update`` de un ``PROTECT`` nacía siempre nulo.

    V2.44: acepta y propaga la lectura del GOBERNADOR (``risk_regime``/``drawdown_band``/
    ``operational_state``) y los flags ``manual``/``portfolio_risk``. Sin esto, la gestión
    de posición solo veía el régimen de mercado y ``RISK_OFF``/``HALTED`` no llegaban.

    P-2: ``bar_low``/``bar_high`` propagan los extremos de la barra al plan de salida.
    """
    return manage_position_outcome(
        position,
        mark_price=mark_price,
        regime=_coerce_operational_regime(regime),
        thesis_invalid=thesis_invalid,
        portfolio_recon_status=portfolio_recon_status,
        expires_at=expires_at,
        now=now,
        template_id=exit_template or None,
        trail_hint=trail_hint,
        trail_stop=trail_stop,
        at=at,
        manual=manual,
        portfolio_risk=portfolio_risk,
        risk_regime=risk_regime,
        drawdown_band=drawdown_band,
        operational_state=operational_state,
        bar_low=bar_low,
        bar_high=bar_high,
    )


def position_manager_package(
    result: PositionManagerResult | None,
    *,
    source_prefix: str = "auto-2.0-position",
) -> DecisionPackage | None:
    """Convierte el resultado del PositionManager en propuesta (o ``None`` si hold).

    AUTO-2: un ``PROTECT`` (trailing/break-even) colapsa aquí a ``None`` **a propósito**
    — un ratchet no vende y no debe inventar una orden — pero ya NO se pierde: el stop
    propuesto se surface con ``position_manager_stop_update`` y el worker lo aplica y lo
    journaliza. ``suggested_price`` sigue siendo el stop vigente, que ahora sí avanza.
    """
    if result is None:
        return None
    if result.order_action == "hold":
        return None
    qty = result.order_qty
    if qty is None or qty <= 0:
        return None
    reasons = ",".join(result.exit_reasons) or "managed"
    return DecisionPackage(
        action="SELL",
        instrument_id=result.position.instrument_id,
        quantity=float(qty),
        suggested_price=float(result.position.current_stop or 0.0),
        source=f"{source_prefix}:{reasons}",
    )


def position_manager_stop_update(
    result: PositionManagerResult | None,
) -> float | None:
    """Stop propuesto por la gestión (``PROTECT``), o ``None`` si no hay ninguno válido.

    AUTO-2: el ``stop_update`` que ``manage_position_outcome`` calculaba se DESCARTABA
    en ``position_manager_package`` (que sólo leía ``order_action``/``order_qty``) y
    ``current_stop`` quedaba congelado en el valor de nacimiento: break-even nunca se
    protegía y el trailing no existía en AUTO. Este es el único surface del stop
    propuesto; aplicarlo es responsabilidad del llamante (con monotonía H2).
    """
    if result is None:
        return None
    raw = result.stop_update
    try:
        stop = float(raw) if raw is not None else None
    except (TypeError, ValueError):
        return None
    if stop is None or stop != stop or stop <= 0:
        return None
    return stop


def build_position_management_journal_entry(
    *,
    instrument_id: str,
    reason_code: str,
    actor: str,
    as_of: str,
    detail: Mapping[str, Any] | None = None,
    strategy_version: str | None = None,
    data_quality: Mapping[str, Any] | None = None,
) -> DecisionJournalEntryRecord:
    """AUTO-2 — journal de la gestión de posición (ratchet, transiciones, degradación).

    El worker V2 no journalizaba la decisión de posición: un ``PROTECT`` sin efecto, un
    rechazo de transición o una protección ausente quedaban mudos. Este evento los hace
    observables sin convertirlos en una orden (un ratchet no vende).

    V2.45/AUTO-5: ``strategy_version`` viaja como clave ADITIVA del ``payload`` (sin
    migración), de modo que la gestión de una posición se atribuye a la estrategia que la
    abrió. Sin versión la clave se omite (la ausencia no se disfraza).
    """
    from uuid import uuid4

    payload: dict[str, Any] = {
        "event": "auto_position_management",
        "instrumentId": instrument_id,
        "reasonCodes": [reason_code],
    }
    if str(strategy_version or "").strip():
        payload["strategyVersion"] = str(strategy_version)
    if detail:
        payload.update(dict(detail))
    from bolsa_analytics.cognitive.data_quality_contract import (  # noqa: PLC0415
        validate_data_quality_contract,
    )

    payload["dataQuality"] = (
        dict(validate_data_quality_contract(data_quality))
        if data_quality is not None
        else _quality_contract_missing(as_of=as_of, source="auto_position_management")
    )
    return DecisionJournalEntryRecord(
        id=f"JNL-{uuid4().hex[:12]}",
        decision_id=f"POS-{uuid4().hex[:12]}",
        event_type="auto_position_management",
        actor=actor,
        created_at=_stamp(as_of),
        instrument_id=instrument_id,
        payload=payload,
    )


def canonical_candidate_key(signal: V2Signal) -> tuple[Any, ...]:
    """Clave canónica de una candidata: orden TOTAL y estable, no el de llegada.

    Orden de prioridad (V2.40.1): edge más alto primero, después versión de estrategia,
    instante de barra, identidad de señal e instrumento. Sirve para dos cosas:

    1. **Deduplicar** señales del mismo instrumento dentro del tick sin depender del orden
       en que el proveedor las entregue (antes ganaba "la primera", que no es determinista).
    2. **Iterar** de forma reproducible, de modo que dos ejecuciones con el mismo conjunto
       de señales produzcan exactamente las mismas decisiones.
    """
    edge = signal.edge
    return (
        -(float(edge)) if edge is not None else 0.0,
        -1.0 if edge is None else 0.0,
        str(signal.strategy_version or ""),
        str(signal.bar_timestamp or ""),
        str(signal.signal_id or ""),
        str(signal.instrument_id or ""),
    )


def entry_decision_id(*, account_id: str, signal: V2Signal) -> str:
    """AUTO-6 — identidad DETERMINISTA de la decisión de una señal (claim de reserva).

    Dos workers/procesos que evalúan la MISMA señal sobre la MISMA barra para la MISMA
    cuenta producen la MISMA identidad de decisión. Es lo que convierte la reserva
    durable en un **claim atómico** (``INSERT ... ON CONFLICT`` sobre su PK derivada) en
    vez de una carrera "leer presupuesto → reservar": el perdedor recibe
    ``inserted=False`` del store y veta su propia emisión, en lugar de apilar un segundo
    compromiso de capital sobre la misma oportunidad.

    Incluye la CUENTA porque el capital —y la PK de ``portfolio_reservations``— es por
    cuenta: la identidad de señal, por sí sola, haría colisionar a dos cuentas que vigilen
    el mismo instrumento. Sin identidad de señal (señal sin barra) se conserva la
    identidad aleatoria histórica: no hay clave estable que reclamar (fail-open al azar
    de siempre, no a un id compartido por accidente).
    """
    signal_id = str(signal.signal_id or "").strip()
    if not signal_id:
        from uuid import uuid4

        return f"dec-{uuid4().hex[:12]}"
    key = f"{str(account_id or '').strip()}\x1f{signal_id}"
    return f"dec-{sha256(key.encode('utf-8')).hexdigest()[:12]}"


def auto_cycle_id(*, account_id: str, signal: V2Signal) -> str:
    """V2.47 — identidad DETERMINISTA del CICLO financiero de una señal.

    Es el hilo que une el ciclo completo de dinero: ``señal → decisión → reserva → orden →
    fill → posición → salida → PnL``. Se acuña con la MISMA clave que la decisión
    (``cuenta + signal_id``) para que dos workers/procesos que evalúan la misma señal
    converjan al MISMO ciclo — si fuera aleatorio, un reintento tras un crash partiría el
    ciclo en dos y la trazabilidad mentiría. Prefijo ``cyc-`` para no confundirlo con
    ``dec-`` (decisión) ni ``RES-`` (reserva).

    Sin identidad de señal (señal sin barra) se conserva el fallback aleatorio histórico,
    igual que la decisión: no hay clave estable que unir.
    """
    signal_id = str(signal.signal_id or "").strip()
    if not signal_id:
        from uuid import uuid4

        return f"cyc-{uuid4().hex[:12]}"
    key = f"{str(account_id or '').strip()}\x1f{signal_id}"
    return f"cyc-{sha256(key.encode('utf-8')).hexdigest()[:12]}"


def auto_opportunity_id(*, signal: V2Signal) -> str:
    """Frente A (trazabilidad financiera) — identidad de PRIMERA CLASE de la oportunidad.

    Hasta ahora la oportunidad se referenciaba por ``signalId`` + ``rank``: el ``rank`` es
    posicional de UNA corrida de ranking y se reasigna en la siguiente, así que **no** es una
    identidad estable de la oportunidad. Esta función acuña una identidad propia y **exenta de
    ranking** a partir de la identidad de señal/barra
    (``signal.signal_id`` = ``instrumento|versión|timeframe|barra|hash``).

    Es del **mercado**, no de la cuenta: la MISMA oportunidad tomada por dos cuentas produce dos
    decisiones (y dos ciclos) que comparten ``opportunityId``. El vínculo con el dinero se cierra
    por ``cycle_id`` (``cuenta + signal_id``), nunca por el ranking.

    Sin identidad de señal (señal sin barra) se conserva el fallback aleatorio histórico: no hay
    clave estable que acuñar.
    """
    signal_id = str(signal.signal_id or "").strip()
    if not signal_id:
        from uuid import uuid4

        return f"opp-{uuid4().hex[:12]}"
    return f"opp-{sha256(signal_id.encode('utf-8')).hexdigest()[:12]}"


def candidate_key(signal: V2Signal, *, allow_distinct_strategies: bool = False) -> str:
    """Clave de la candidata dentro del tick (identidad explícita, no ``(cuenta, instr, bar)``).

    Por defecto es el **instrumento**: una sola oportunidad por símbolo y tick, como el
    comportamiento histórico. Con ``allow_distinct_strategies`` pasa a ser
    ``instrumento#versión`` (y el instrumento a secas cuando la señal no declara versión):
    dos ``strategy_version`` DISTINTAS sobre el mismo instrumento/barra dejan de colapsar y
    llegan como dos candidatas al ranking y a la cartera. La clave es un identificador
    OPACO para el pipeline (el instrumento real se recupera de la señal), de modo que el
    optimizador puede distinguir dos candidatas del mismo símbolo.
    """
    instrument = str(signal.instrument_id or "")
    if not allow_distinct_strategies:
        return instrument
    version = str(signal.strategy_version or "").strip()
    return f"{instrument}#{version}" if version else instrument


def _dedupe_candidates(
    signals: Iterable[V2Signal], *, allow_distinct_strategies: bool = False
) -> tuple[dict[str, V2Signal], tuple[tuple[V2Signal, V2Signal], ...]]:
    """Una candidata por CLAVE, la de clave canónica MENOR (la mejor/estable).

    Devuelve ``(ganadoras, superadas)`` donde ``superadas`` son pares
    ``(superada, ganadora)``: la candidata descartada y la que la superó. V2.47 hace
    EXPLÍCITA la política — cada superada se journaliza con ambos ``signal_id`` y
    ``strategy_version`` (``signal_superseded_by_candidate``) en vez de desaparecer en
    silencio. El par se devuelve en vez de journalizarse aquí para que esta función siga
    siendo pura.
    """
    best: dict[str, V2Signal] = {}
    superseded: list[tuple[V2Signal, V2Signal]] = []
    for signal in signals:
        key = candidate_key(signal, allow_distinct_strategies=allow_distinct_strategies)
        current = best.get(key)
        if current is None:
            best[key] = signal
            continue
        if canonical_candidate_key(signal) < canonical_candidate_key(current):
            superseded.append((current, signal))
            best[key] = signal
        else:
            superseded.append((signal, current))
    return best, tuple(superseded)


def _context_for_signal(signal: V2Signal) -> TradeContext:
    """Estado explícito de los gates de cartera para una señal del tick.

    Con ``trade_context`` el llamante ya resolvió estado y frescura (vía preferente). Sin
    él se sintetiza desde los valores sueltos: un valor presente es ``KNOWN`` y un ausente
    es ``UNKNOWN`` ⇒ el motor lo veta. Nunca "exento por no saber".
    """
    if signal.trade_context is not None:
        return signal.trade_context
    return TradeContext.from_legacy(
        sector=signal.sector,
        liquidity_notional=signal.liquidity_notional,
        correlation=None,
    )


def _working_snapshot(snapshot: Any, ledger: ReservationLedger) -> Any:
    """Foto de trabajo del tick: base + las reservas VIVAS, con su riesgo reservado.

    La fuente es el ``ReservationLedger`` del tick (AUTO-1), no una lista local: cada
    aprobación reserva con identidad y aquí se proyecta como posición comprometida para
    que ``risk_used`` incluya el riesgo ya reservado y la exposición (total/sector/activo)
    se recalcule con él. Sin esto, N candidatos del mismo tick se decidían cada uno
    creyendo ``risk_used = 0`` y el presupuesto de riesgo se podía multiplicar por N (el
    hallazgo más grave de la auditoría de v2.40-beta).

    ``risk_used`` solo se sobrescribe cuando alguna reserva **declara** su riesgo: si no
    hay dato, se conserva el de la base (nunca un 0 engañoso).

    El notional ya reservado tampoco es poder de compra: se descuenta de
    ``cash``/``buying_power``. Sin esta resta, N candidatas del mismo tick decidían cada
    una contra la caja completa (``cash = 80k`` ⇒ 4 × 20k con 25k disponibles). Es una
    reserva de CAPITAL, complementaria a la de riesgo.
    """
    committed = ledger.committed_positions()
    if not committed or snapshot is None:
        return snapshot
    committed_risk = 0.0
    has_committed_risk = False
    committed_notional = 0.0
    for position in committed:
        if position.risk_amount is not None:
            has_committed_risk = True
            committed_risk += max(0.0, float(position.risk_amount))
        if position.market_value is not None:
            committed_notional += max(0.0, float(position.market_value))
    risk_used = snapshot.risk_used
    # AUTO hardening (v2.43.2): solo se puede SUMAR el riesgo reservado cuando la base
    # está MEDIDA. Un ``snapshot.risk_used = None`` significa "alguna posición abierta no
    # declara su riesgo" ⇒ la cartera tiene ``gross_risk`` DESCONOCIDO. El antiguo
    # ``(None or 0.0) + committed_risk`` convertía esa ausencia en un total medido y el
    # motor dejaba de vetar por medición incompleta: es exactamente "riesgo no medido ≠
    # riesgo 0" (R2), reintroducido por el snapshot de trabajo. Se conserva la ausencia y
    # se reenvía la medición tal cual para que el rebuild no la re-derive a COMPLETE.
    if has_committed_risk and snapshot.risk_is_complete:
        risk_used = round(((snapshot.risk_used or 0.0) + committed_risk) * 10000) / 10000
    cash, buying_power = _reserve_committed_cash(
        cash=snapshot.cash,
        buying_power=snapshot.buying_power,
        committed_notional=committed_notional,
    )
    return build_auto_portfolio_snapshot(
        account_id=snapshot.account_id,
        capital=snapshot.capital,
        cash=cash,
        equity=snapshot.equity,
        buying_power=buying_power,
        positions=tuple(snapshot.positions) + tuple(committed),
        open_orders=snapshot.open_orders,
        order_book_measurement=snapshot.order_book_measurement,
        daily_pnl=snapshot.daily_pnl,
        realized_pnl=snapshot.realized_pnl,
        unrealized_pnl=snapshot.unrealized_pnl,
        risk_used=risk_used,
        risk_budget=snapshot.risk_budget,
        # La medición NO se re-deriva: un ``risk_used`` explícito se leería como una
        # AFIRMACIÓN completa en el rebuild y borraría el ``UNKNOWN`` de la base.
        risk_measurement=snapshot.risk_measurement,
        drawdown_pct=snapshot.drawdown_pct,
        active_strategies=snapshot.active_strategies,
        market_regime=snapshot.market_regime,
        last_reconciliation=snapshot.last_reconciliation,
        data_freshness=snapshot.data_freshness,
        as_of=snapshot.as_of,
    )


def _reserve_committed_cash(
    *, cash: float | None, buying_power: float | None, committed_notional: float
) -> tuple[float | None, float | None]:
    """Descuenta el notional comprometido en el tick del cash y del poder de compra.

    Nunca ``None`` → número: sin dato se conserva la ausencia (fail-closed aguas abajo).
    El clamp a 0 evita publicar un poder de compra negativo, que no es un hecho.
    """
    if committed_notional <= 0:
        return cash, buying_power

    def _net(value: float | None) -> float | None:
        if value is None:
            return None
        return round(max(0.0, float(value) - committed_notional) * 10000) / 10000

    return _net(cash), _net(buying_power)


def _reservation_for(
    signal: V2Signal,
    decision: PortfolioDecision,
    *,
    account_id: str,
    tick_id: str,
    created_at: str,
    cycle_id: str | None = None,
) -> PortfolioReservation | None:
    """Reserva del tick para una aprobación: identidad + dimensiones comprometidas.

    ``reserved_cash`` es el notional comprometido y ``reserved_risk`` el presupuesto de
    riesgo consumido (``riskAmount``), que es lo que el motor compromete — no la pérdida
    del stop, que con coste real es menor. El ``TradingCost`` viaja aparte para que el
    journal pueda mostrar la pérdida esperada real (stop + fricciones).

    La reserva lleva la CUENTA del snapshot (AUTO-1b): sin ella la fila durable quedaría
    con ``account_id`` NULL y la lectura "reservas vivas de ESTA cuenta" no la vería —
    el compromiso se perdería en el arranque siguiente.

    ``None`` si la aprobación no trae una cantidad reservable: el llamante lo trata como
    veto (``reservation_failed``), nunca como reserva de 0.
    """
    allocation = decision.allocation or {}
    quantity = allocation.get("quantity")
    try:
        reservable = float(quantity) if quantity is not None else 0.0
    except (TypeError, ValueError):
        reservable = 0.0
    if reservable <= 0:
        return None
    plan = decision.trade_plan
    entry = plan.entry if plan is not None and plan.entry else signal.price
    stop = plan.structural_stop if plan is not None else None
    return build_reservation(
        reservation_id=f"RES-{decision.decision_id}",
        account_id=account_id,
        tick_id=tick_id,
        instrument_id=signal.instrument_id,
        side="buy",
        sector=decision.sector if decision.sector is not None else signal.sector,
        strategy_version_id=signal.strategy_version,
        quantity=reservable,
        entry=entry,
        stop=stop,
        reserved_cash=allocation.get("positionValue"),
        reserved_risk=allocation.get("riskAmount"),
        cost=coerce_trading_cost(allocation.get("tradingCost")),
        created_at=created_at or None,
        cycle_id=cycle_id,
    )


def _risk_state_for(snapshot: Any, ledger: ReservationLedger) -> PortfolioRiskState:
    """Estado de riesgo del tick: posiciones abiertas + reservas vivas.

    El desglose sectorial de las posiciones se mide aquí (una posición sin ``risk_amount``
    no aporta 0: cuenta como NO medida y degrada el ``measurement``) y el de las reservas
    lo aporta el libro. Es la foto con la que se puede responder "cuánto riesgo tenía el
    tick comprometido" sin reconstruir nada a mano.

    Traducción de "medido 0" vs "no medido": el snapshot deja ``risk_used`` a ``None``
    también cuando no hay NINGUNA posición que medir (cartera vacía), que es un 0 medido y
    exacto, no una ausencia. Si se pasara ``None`` tal cual, el estado publicaría
    ``gross_risk = None`` sobre un total conocido. Solo se traduce a 0 cuando no queda
    ninguna posición sin medir: con una sola posición sin ``risk_amount`` el total sigue
    siendo desconocido y se publica ``None`` (fail-closed).
    """
    positions = getattr(snapshot, "positions", ()) or ()
    by_sector, unmeasured = sector_risk_from_positions(positions)
    risk_used = getattr(snapshot, "risk_used", None)
    if risk_used is None and unmeasured == 0:
        risk_used = 0.0
    return build_portfolio_risk_state(
        ledger=ledger,
        position_risk_total=risk_used,
        position_risk_by_sector=by_sector,
        unmeasured_positions=unmeasured,
        pending_risk=getattr(snapshot, "pending_risk", 0.0),
    )


def _stamp(as_of: str) -> str:
    if as_of:
        return as_of
    from datetime import UTC, datetime

    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


# Motivos de descarte de una señal ANTES de decidir (auditables en el journal). El DUEÑO de
# los tres literales es ``bolsa_analytics.cognitive.signal_identity`` (S10) y se importan de
# allí: se re-exportan por este módulo (``__all__`` los lista) para que el contrato público
# del journal no cambie, pero el literal vive en un solo sitio.
# ``signal_duplicate``: la MISMA señal sobre la MISMA barra ya se consumió.
# ``signal_stale``: la señal caducó.
# ``signal_identity_missing`` (V2.40.1): sin identidad no hay idempotencia, deduplicación,
# auditoría ni replay posibles.
# V2.47 — el dedupe por instrumento YA NO es silencioso: cada candidata descartada porque
# otra de la misma clave canónica (mismo instrumento — y misma versión salvo
# ``allow_distinct_strategies``) la superó queda journalizada con AMBOS ``signal_id`` y
# ``strategy_version``. La discriminación depende de identidad + versión + política de
# cartera, nunca de ``(cuenta, instrumento, barra)`` a secas.
SIGNAL_SUPERSEDED_BY_CANDIDATE = "signal_superseded_by_candidate"
# El libro del worker sostiene UNA posición por instrumento: si la política deja competir a
# dos estrategias sobre el mismo instrumento y AMBAS ganan la cartera, la segunda no es
# representable. Se declara con este motivo (fail-closed) en vez de emitir dos entradas
# sobre el mismo símbolo o de pisar una silenciosamente.
SIGNAL_DISTINCT_STRATEGY_NOT_REPRESENTABLE = "signal_distinct_strategy_not_representable"


def _signal_rejection(
    signal: V2Signal, *, consumed: set[str], as_of: str
) -> str | None:
    """Motivo por el que la señal no debe generar una oportunidad nueva (o ``None``).

    Tres reglas, en este orden:

    0. ``signal_identity_missing`` — la señal no trae identidad verificable. V2.40.1: en
       AUTO la ausencia de identidad es un VETO, no una degradación aceptable. Sin
       identidad no se puede garantizar idempotencia (no re-operar la misma barra),
       deduplicación, auditoría ni replay; sacrificar eso por disponibilidad es
       exactamente lo que un sistema autónomo no debe hacer. La causa raíz (timeframe mal
       configurado, reloj sin zona, instrumento vacío) se arregla en la fuente, no
       relajando el gate.
    1. ``signal_duplicate`` — la identidad (instrumento+versión+timeframe+barra+acción)
       ya se consumió: es la MISMA señal sobre la MISMA barra re-emitida por el turno
       siguiente (worker 60s sobre señal D1), no una oportunidad nueva.
    2. ``signal_stale`` — la señal caducó (``valid_until < as_of``): alimentar una
       decisión con una barra vieja sería decidir sobre datos que ya no rigen.

    S10: las tres reglas NO se reescriben aquí — se delegan en ``claim_signal_id``, que es
    el dueño del vocabulario y del orden. Un llamador no puede "olvidar" el resultado del
    claim: el objeto o trae identidad reclamada o trae motivo, nunca un ``None`` neutro.
    """
    claim = claim_signal_id(
        str(signal.signal_id or "").strip(),
        valid_until=str(signal.valid_until or ""),
        as_of=as_of,
        consumed=consumed,
    )
    if claim.is_claimed:
        return None
    return claim.reason


def _opportunity_row(
    signal: V2Signal | None,
    *,
    status: str,
    reason: str = "",
) -> OpportunityRow:
    """V2.45/AUTO-5 — fila del embudo para UNA candidata vista en el tick.

    ``reference_price`` es el precio de la señal (la referencia del coste de oportunidad);
    ``subsequent_price`` lo rellena después el worker con el primer precio observado
    DESPUÉS del descarte. Sin señal (defensa) la fila se declara sin precio ni versión —
    nunca se inventa una referencia.
    """
    instrument_id = str(getattr(signal, "instrument_id", "") or "")
    version = str(getattr(signal, "strategy_version", "") or "")
    price_raw = getattr(signal, "price", None)
    reference: Decimal | None = None
    if price_raw is not None:
        try:
            candidate = Decimal(str(price_raw))
        except (ArithmeticError, ValueError):
            candidate = None
        if candidate is not None and candidate.is_finite() and candidate > 0:
            reference = candidate
    return OpportunityRow(
        instrument_id=instrument_id,
        status=status,
        reason=str(reason or ""),
        strategy_version=version,
        reference_price=reference,
    )


def _quality_contract_missing(*, as_of: Any, source: str) -> dict[str, Any]:
    """Contrato fail-closed cuando una decisión no trae ``dataQuality``."""
    from bolsa_analytics.cognitive.data_quality_contract import (  # noqa: PLC0415
        DATA_QUALITY_CONTRACT_VERSION,
        build_data_quality_contract,
    )

    return build_data_quality_contract(
        {
            "marketData": {
                "value": None,
                "valueState": "unknown",
                "freshness": "unknown",
                "source": source,
                "version": DATA_QUALITY_CONTRACT_VERSION,
                "reason": "decision_quality_missing",
            }
        },
        as_of=as_of or None,
        provenance={"source": source, "version": DATA_QUALITY_CONTRACT_VERSION},
    )


def _quality_contract_from_decision(
    decision: Any, *, as_of: Any, source: str = "auto_v2_entry"
) -> dict[str, Any]:
    from bolsa_analytics.cognitive.data_quality_contract import (  # noqa: PLC0415
        validate_data_quality_contract,
    )

    raw = getattr(decision, "data_quality", None)
    if raw is None:
        return _quality_contract_missing(as_of=as_of, source=source)
    return dict(validate_data_quality_contract(raw))


def _quality_contract_for_signal(
    signal: V2Signal, *, as_of: Any, source: str = "auto_v2_entry_signal"
) -> dict[str, Any]:
    """Contrato de calidad de una señal rechazada/HOLD (valores reales, sin relleno)."""
    from bolsa_analytics.cognitive.data_quality_contract import (  # noqa: PLC0415
        DATA_QUALITY_CONTRACT_VERSION,
        build_data_quality_contract,
    )

    price_raw = getattr(signal, "price", None)
    price_state = None
    price_value: Any = None
    if price_raw is not None:
        try:
            candidate = float(price_raw)
        except (TypeError, ValueError):
            candidate = None
        if candidate is None or not math.isfinite(candidate) or candidate <= 0:
            price_state = "unavailable"
        else:
            price_value = candidate
    fields: dict[str, Any] = {
        "price": {
            "value": price_value,
            "valueState": price_state,
            "observedAt": getattr(signal, "bar_timestamp", None),
            "dimension": "market_data",
            "source": source,
            "version": DATA_QUALITY_CONTRACT_VERSION,
        }
    }
    liquidity = getattr(signal, "liquidity_notional", None)
    if liquidity is not None:
        try:
            liq_value = float(liquidity)
            if not math.isfinite(liq_value):
                liq_value = None
        except (TypeError, ValueError):
            liq_value = None
        fields["liquidity"] = {
            "value": liq_value,
            "valueState": None if liq_value is not None else "unavailable",
            "observedAt": getattr(signal, "bar_timestamp", None),
            "dimension": "volume",
            "source": source,
            "version": DATA_QUALITY_CONTRACT_VERSION,
        }
    return build_data_quality_contract(
        fields,
        as_of=as_of or None,
        provenance={"source": source, "version": DATA_QUALITY_CONTRACT_VERSION},
    )


def _rejected_signal_entry(
    signal: V2Signal,
    reason: str,
    *,
    actor: str,
    as_of: str,
    score: OpportunityScore | None = None,
    detail: Mapping[str, Any] | None = None,
) -> DecisionJournalEntryRecord:
    """Entrada de journal de una señal descartada por identidad/frescura.

    ``score`` (V2.40.4) solo llega para las candidatas descartadas DESPUÉS del rankeo
    (``top_n_excluded``): el score es el REAL del ranking y se publica porque
    "no la evalué" no es lo mismo que "no tenía edge". Para los descartes previos al
    ranking (identidad/frescura) no existe score y la clave se omite.

    ``detail`` (V2.47) añade claves ADITIVAS al ``payload`` (p. ej. la candidata que
    superó a esta en el dedupe): el journal durable no gana columnas, gana contexto.
    """
    from uuid import uuid4

    payload: dict[str, Any] = {
        "event": "auto_entry_decision",
        "instrumentId": signal.instrument_id,
        "action": "BUY",
        "approved": False,
        "reasonCodes": [reason],
        "regime": None,
        "sector": signal.sector,
        "tradePlan": None,
        "risk": None,
        "signalId": signal.signal_id,
        "barTimestamp": signal.bar_timestamp,
        "validUntil": signal.valid_until,
        "indicator": "strategy",
        "dataQuality": _quality_contract_for_signal(signal, as_of=as_of),
    }
    # V2.45/AUTO-5 — identidad de estrategia ADITIVA en el ``payload`` JSONB (sin migración:
    # el journal durable no tiene columna de estrategia y no la gana aquí). Sin versión la
    # clave se OMITE: la ausencia es información, jamás se inventa un "unversioned".
    if str(signal.strategy_version or "").strip():
        payload["strategyVersion"] = str(signal.strategy_version)
    if detail:
        payload.update(dict(detail))
    if score is not None:
        payload["opportunityScore"] = score.combined
        payload["rank"] = score.rank

    return DecisionJournalEntryRecord(
        id=f"JNL-{uuid4().hex[:12]}",
        decision_id=f"REJ-{uuid4().hex[:12]}",
        event_type="auto_entry_decision",
        actor=actor,
        created_at=_stamp(as_of),
        instrument_id=signal.instrument_id,
        payload=payload,
    )


def _superseded_candidate_entry(
    superseded: V2Signal,
    winner: V2Signal,
    *,
    actor: str,
    as_of: str,
) -> DecisionJournalEntryRecord:
    """V2.47 — journal de la candidata SUPERADA por otra en el dedupe del tick.

    La política de colisión deja de ser silenciosa: esta entrada documenta, con motivo
    tipificado ``signal_superseded_by_candidate``, QUÉ candidata se descartó y CUÁL la
    superó, con ambos ``signal_id`` y ``strategy_version``. La discriminación depende de
    identidad + versión + política de cartera, nunca de ``(cuenta, instrumento, barra)``.
    """
    return _rejected_signal_entry(
        superseded,
        SIGNAL_SUPERSEDED_BY_CANDIDATE,
        actor=actor,
        as_of=as_of,
        detail={
            "supersededSignalId": str(superseded.signal_id or ""),
            "supersededStrategyVersion": str(superseded.strategy_version or ""),
            "supersededBySignalId": str(winner.signal_id or ""),
            "supersededByStrategyVersion": str(winner.strategy_version or ""),
            "supersededByEdge": winner.edge,
            # Dos versiones distintas del mismo instrumento: la información que hace
            # explícito POR QUÉ la clave de candidata importa (con
            # ``allow_distinct_strategies`` no se habrían superado entre sí).
            "distinctStrategies": bool(
                str(winner.strategy_version or "") != str(superseded.strategy_version or "")
            ),
        },
    )


def _expected_value_for_decision(
    signal: V2Signal,
    decision: PortfolioDecision,
    cfg: V2Tunables,
) -> ExpectedValue | None:
    """V2.47 — economía de una decisión APROBADA, con la geometría que la dimensionó.

    Se usa cuando el optimizador NO corrió (o no tiene candidata para esta clave): en ese
    caso la economía NO se había medido en ningún sitio, y dimensionar el panel con un
    cero sería inventarla. Se recalcula con la MISMA fórmula del optimizador
    (``quantity``/``stopDistance`` de su propio ``allocation``) para que el número que ve
    el operador sea el de su decisión, no el de una foto paralela.

    ``None`` cuando la decisión no está aprobada: una oportunidad vetada no tiene economía
    que publicar (y publicarla invitaría a leer un rechazo como una compra perdida).
    """
    if not decision.approved:
        return None
    allocation = decision.allocation or {}
    quantity = _finite_or_none(allocation.get("quantity"))
    distance = _finite_or_none(allocation.get("stopDistance"))
    entry = float(signal.price) if signal.price and signal.price > 0 else None
    direction = entry_direction(signal)
    if direction == "long":
        stop = (entry - distance) if (entry is not None and distance is not None) else None
    elif direction == "short":
        stop = (entry + distance) if (entry is not None and distance is not None) else None
    else:
        stop = None
    return build_expected_value(
        entry=entry,
        stop=stop,
        target=signal.target_price,
        quantity=quantity,
        p_win=signal.p_win,
        avg_win_r=signal.avg_win_r,
        avg_loss_r=signal.avg_loss_r,
        direction=direction,
        cost_model=cfg.cost_model,
    )


def _declared_number(row: Mapping[str, Any], key: str) -> float | None:
    """Número declarado por una propuesta; ``None`` si falta o no es numérico.

    Doctrina «Sin dato todavía»: un hueco no se convierte en ``0.0`` (un stop en 0 sería
    una geometría inventada, no un dato ausente).
    """
    value = row.get(key)
    if value is None or isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _json_safe_number(row: Mapping[str, Any], key: str) -> float | None:
    """Nivel declarado saneado para el journal: un no finito viaja como ``None``.

    El detalle del veto se sella en el journal (``JSONB``): ``json.dumps`` escribiría
    ``NaN``/``Infinity`` y PostgreSQL rechaza ese JSON como inválido. La AUSENCIA del
    número no oculta nada — el motivo (``geometry_not_finite``) es el que lo declara.
    """
    value = _declared_number(row, key)
    if value is None or not math.isfinite(value):
        return None
    return value


def _journal_entry(
    decision: PortfolioDecision,
    *,
    actor: str,
    as_of: str,
    strategy_version: str | None = None,
    strategy_preset_key: str | None = None,
    feature_source: str | None = None,
    signal_window_bars: int | None = None,
    warmup_bars: int | None = None,
    signal_window_source: str | None = None,
    gated_state: GatedState | None = None,
    cycle_id: str | None = None,
    signal_id: str | None = None,
    opportunity_id: str | None = None,
    score: OpportunityScore | None = None,
    expected_value: ExpectedValue | None = None,
    adaptive: AdaptivePlan | None = None,
    market_regime: str | None = None,
    entry_regime_scope: str | None = None,
    daily_proposal: Mapping[str, Any] | None = None,
    proposal_price_conflict_detail: Mapping[str, Any] | None = None,
    portfolio_policy_detail: Mapping[str, Any] | None = None,
) -> DecisionJournalEntryRecord:
    from uuid import uuid4

    payload: dict[str, Any] = {
        "event": "auto_entry_decision",
        "instrumentId": decision.instrument_id,
        "action": decision.action,
        "approved": decision.approved,
        "reasonCodes": list(decision.reason_codes),
        # ADR-047: con ``market_regime`` el campo histórico ``regime`` sigue siendo el
        # AGREGADO del tick (declaración) y el régimen que vetó la entrada viaja aparte en
        # ``entryRegime``. Sin ``market_regime`` el payload es el de siempre.
        "regime": str(market_regime or decision.regime or ""),
        "sector": decision.sector,
        "tradePlan": None if decision.trade_plan is None else decision.trade_plan.to_dict(),
        "risk": decision.allocation,
        # V2.40.4 — violaciones de coherencia del TradePlan (vacío si fue válido).
        "planViolations": list(decision.plan_violations),
    }
    if entry_regime_scope and str(decision.regime or "").strip():
        # Procedencia EXACTA del veto de régimen: el régimen del PROPIO instrumento.
        payload["entryRegime"] = str(decision.regime)
        payload["entryRegimeScope"] = str(entry_regime_scope)
    # V2.45/AUTO-5 — identidad de estrategia ADITIVA (misma doctrina que el rechazo: la
    # clave se omite si no hay versión). Permite atribuir la decisión del día sin migración.
    if str(strategy_version or "").strip():
        payload["strategyVersion"] = str(strategy_version)
    # H1 — identidad EXACTA de la estrategia (``preset_key``): clave ADITIVA del payload
    # (JSONB, sin migración ni columna). Es la que permite la join exacta contra la
    # estrategia que originó la decisión. Se OMITE si no hay preset: la ausencia es
    # información, jamás un relleno (misma doctrina que ``strategyVersion``).
    if str(strategy_preset_key or "").strip():
        payload["strategyPresetKey"] = str(strategy_preset_key)
    # O-6 — PROCEDENCIA de la feature y tamaño de la ventana: claves ADITIVAS (JSONB, sin
    # migración). Son lo que separa un HOLD por «no había señal» de un HOLD por «la ventana
    # no alcanza el warmup» o por «la feature venía close-only»: sin ellas las tres filas
    # son la misma. Se OMITEN si no hay dato (la ausencia es información, no un relleno), y
    # ``signalWindowBars = 0`` no se publica porque una ventana de cero no es una ventana.
    if str(feature_source or "").strip():
        payload["featureSource"] = str(feature_source)
    if signal_window_bars is not None and signal_window_bars > 0:
        payload["signalWindowBars"] = int(signal_window_bars)
    # B-1 — la ventana EFECTIVA se puede auditar: ``warmupBars`` es lo que el preset exige
    # (medido) y ``signalWindowSource`` de dónde salió (``env`` o ``preset_warmup``). Sin
    # estas claves no se puede distinguir «la env ya cubría» de «se subió para cubrirlo».
    if warmup_bars is not None:
        payload["warmupBars"] = int(warmup_bars)
    if str(signal_window_source or "").strip():
        payload["signalWindowSource"] = str(signal_window_source)
    # ADR-048 — estado ``gated`` con procedencia (JSONB, sin migración). Se OMITE sin dato:
    # un ``holdsLong = false`` inventado volvería a convertir «no pude leer el libro» en «sin
    # posición», que es exactamente la confusión que este campo existe para evitar.
    if gated_state is not None:
        payload["gatedState"] = gated_state.to_dict()
    # V2.47 — el ciclo financiero viaja en el payload (JSONB, sin migración): es el hilo
    # que une esta decisión con su reserva, su orden, su fill, su posición y su PnL.
    if str(cycle_id or "").strip():
        payload["cycleId"] = str(cycle_id)
    # V2.88.99 — la IDENTIDAD de la OPORTUNIDAD viaja con la decisión para que el monitor
    # pueda demostrar la etapa ``oportunidad → decisión`` de una operación TOMADA: el
    # ``signalId`` que la originó, su ``opportunityScore`` combinado y el ``rank`` del
    # ranking. Los candidatos RECHAZADOS ya publican score/rank, pero su ``decision_id``
    # (``REJ-…``) no enlaza con el ciclo; sin estas claves la etapa ``TOP_N`` quedaba
    # estructuralmente indemostrable para lo que de verdad se operó. Cada clave se OMITE
    # si no hay dato: la ausencia es información, jamás un relleno.
    if str(signal_id or "").strip():
        payload["signalId"] = str(signal_id)
    # Frente A — identidad de PRIMERA CLASE de la oportunidad, EXENTA de ranking: el ``rank``
    # es posicional de una corrida y se reasigna; este id es estable por señal/barra. Viaja
    # con la decisión para que el vínculo ``oportunidad → decisión → ciclo → PnL`` sea
    # demostrable sin depender del ranking. La clave se OMITE si no hay dato.
    if str(opportunity_id or "").strip():
        payload["opportunityId"] = str(opportunity_id)
    # Handoff ESTUDIO → AUTO — la PROPUESTA DURABLE que originó este plan: su fila, la
    # identidad del plan y la vela que la alimentó. Es lo que permite a la cadena
    # demostrar «señal → plan → ciclo» por IGUALDAD de identidades y no por símbolo.
    # Las claves se OMITEN si no hay propuesta (la ausencia es información, no un relleno).
    if daily_proposal is not None:
        proposal_payload = {
            key: daily_proposal.get(key)
            for key in (
                "proposalId",
                "planId",
                "signalId",
                "barDate",
                "barLagDays",
                "day",
            )
            if daily_proposal.get(key) is not None
        }
        if proposal_payload:
            payload["dailyProposal"] = proposal_payload
    # D-1 — el contraste precio vivo ↔ geometría publicada que vetó la adopción. Es una
    # clave ADITIVA (JSONB, sin migración) y se OMITE cuando no hubo conflicto: la
    # ausencia es información, jamás un relleno.
    if proposal_price_conflict_detail is not None:
        payload["proposalPriceConflict"] = dict(proposal_price_conflict_detail)
    if portfolio_policy_detail is not None:
        detail = dict(portfolio_policy_detail)
        payload["portfolioPolicyV2"] = detail
        for key in ("orderMode", "policyVersion", "inputHash", "allocationTrace"):
            if key in detail:
                payload[key] = detail[key]
    if decision.opportunity_score is not None:
        payload["opportunityScore"] = decision.opportunity_score
    if score is not None and score.rank is not None:
        payload["rank"] = score.rank
    # F5 — el MOTIVO DE SELECCIÓN por ciclo: el desglose del score de ranking (los factores
    # que situaron la oportunidad en el TOP-N, ``OpportunityScore.components``). El ``rank`` y
    # el ``opportunityScore`` ya viajaban, pero sin los COMPONENTES el "por qué entró en el
    # TOP-N" no era reconstruible desde el journal de la operación: vivían sólo en la foto TOP3
    # (``top3_opportunities``, clave ``runId``), no ligados al ``cycleId``. ADITIVO (JSONB, sin
    # migración) y NO toca la decisión: la clave se OMITE si no hay componentes (la ausencia es
    # información, jamás un relleno). El read-model lo publica como la etapa ``TOP_N``.
    if score is not None and score.components:
        payload["opportunityComponents"] = {
            str(name): float(value) for name, value in score.components.items()
        }
    # V2.48/AUTO-8 — la asignación Adaptive que estrechó (o dejó intacto) el techo de
    # riesgo de esta estrategia. Solo se publica cuando Adaptive está activo Y hay algo
    # que declarar (multiplicador < 1): con el flag OFF o sin estrechamiento, el payload
    # es el histórico (byte-idéntico).
    if adaptive is not None:
        version = str(strategy_version or "").strip()
        if version:
            multiplier = adaptive.risk_multiplier_for(version)
            if multiplier < 1.0:
                payload["adaptive"] = {
                    "riskMultiplier": multiplier,
                    "regime": adaptive.regime,
                    # V2.49/AUTO-8.1 — la versión de POLÍTICA que produjo la decisión y la
                    # evidencia que la sustentó: sin ellas, "¿por qué AUTO estrechó esta
                    # operación?" no es contestable desde el journal. Solo se publican
                    # cuando HAY estrechamiento (con el flag OFF o neutral, el payload es
                    # el histórico, byte-idéntico).
                    "policyVersion": adaptive.policy_version,
                    "evidence": adaptive.evidence_for(version),
                }
    # V2.47 — la ECONOMÍA de la decisión viaja con ella: sin ella el operador ve el plan
    # pero no su valor esperado, y el neto no es reconstruible aguas abajo. Se publican las
    # claves de ``ExpectedValue.to_dict()`` que la superficie consume, y SIEMPRE con su
    # estado de medición: un EV no medido se declara (``expectedMeasurement``), jamás se
    # publica como un ``0`` que afirmaría "esta operación no deja dinero".
    if expected_value is not None:
        expected_payload = expected_value.to_dict()
        payload["expectedR"] = expected_payload["expectedR"]
        payload["netExpectedCurrency"] = expected_payload["netExpectedCurrency"]
        payload["expectedMeasurement"] = expected_payload["measurement"]
        if expected_payload["notes"]:
            payload["expectedNotes"] = expected_payload["notes"]
    # V2.43/AUTO-3 — las TRES dimensiones del gobernador en TODA decisión no-trade
    # (criterio de salida del roadmap): ``marketRegime``/``riskRegime`` son HECHOS con
    # fuente y ``operationalState`` es el PERMISO derivado. Se emiten SOLO cuando el
    # gobernador se consultó, para que con el flag OFF el payload sea el histórico.
    if decision.operational_state is not None:
        payload["marketRegime"] = decision.market_regime
        payload["riskRegime"] = decision.risk_regime
        payload["operationalState"] = decision.operational_state
    # A-02 — TODA decisión lleva contrato de calidad versionado (JSONB, sin migración).
    payload["dataQuality"] = _quality_contract_from_decision(
        decision, as_of=as_of, source="auto_v2_entry"
    )

    return DecisionJournalEntryRecord(
        id=f"JNL-{uuid4().hex[:12]}",
        decision_id=decision.decision_id,
        event_type="auto_entry_decision",
        actor=actor,
        created_at=_stamp(as_of),
        instrument_id=decision.instrument_id,
        payload=payload,
    )


def regime_exit_only(regime: str | None) -> bool:
    """True si el régimen (operativo o de barras) fuerza modo exit-only."""
    return regime_is_exit_only(_coerce_operational_regime(regime))


# ── Régimen operativo real desde el clasificador de barras de discovery ───────────
#
# ``discovery_market_regime_v0`` es determinista, as-of y sin red: clasifica un tramo de
# barras en ``trend_up/trend_down/range/high_vol`` (o vacío). Es exactamente la fuente
# que AUTO necesita para no inventar régimen, y ya es la que etiqueta los trials del LAB.

# Prioridad del agregado del universo: gana el veredicto MÁS CONSERVADOR presente. Un
# solo instrumento en ``high_vol`` basta para que el mercado se lea como revuelto, y un
# solo ``trend_down`` impide declarar ``trend_up`` global (nunca se pinta de verde un
# universo mixto).
_REGIME_CONSERVATIVE_PRIORITY: tuple[str, ...] = (
    REGIME_HIGH_VOL,
    REGIME_TREND_DOWN,
    REGIME_RANGE,
    REGIME_TREND_UP,
    # V2.43/AUTO-3: ``low_vol`` (solo lo produce la matematica ``v1``, opt-in) es el
    # veredicto MENOS conservador: un mercado calmado y sin direccion no puede pintar de
    # riesgo un universo mixto, así que va el ultimo. No es "libre": el eje operativo lo
    # lee como ``LOW_VOLATILITY`` (permite entrada) y el gobernador lo lee como
    # ``VolatilityBand.LOW``.
    REGIME_LOW_VOL,
)


def aggregate_trial_regime(regimes: Iterable[str | None]) -> str:
    """Régimen agregado del universo: el veredicto más conservador presente.

    Sin ningún régimen clasificable devuelve ``NO_REGIME`` (fail-closed ⇒ el eje
    operativo lo lee como ``UNKNOWN`` ⇒ exit-only).
    """
    present = {str(r or "").strip() for r in regimes}
    for label in _REGIME_CONSERVATIVE_PRIORITY:
        if label in present:
            return label
    return NO_REGIME


@dataclass
class DiscoveryRegimeSource:
    """Fuente de régimen operativo respaldada por barras (as-of, determinista).

    ``refresh()`` es la parte async (trae barras del universo y clasifica cada una);
    ``__call__()`` es la lectura síncrona que el hot path usa en el tick, de modo que
    decidir no depende de I/O. Un fallo al leer barras deja el régimen en ``NO_REGIME``
    (⇒ ``UNKNOWN`` ⇒ exit-only): nunca se asume un mercado operable por error.

    ADR-047: ``refresh()`` conserva además la etiqueta POR SÍMBOLO. ``by_symbol()`` es la
    lectura que la barrera usa para vetar cada entrada con el régimen de SU instrumento;
    ``__call__()`` sigue devolviendo el agregado y se queda como **declaración** de
    contexto (``marketRegime``), no como veto.
    """

    bars_provider: Callable[[], Awaitable[Mapping[str, Sequence[Any]]]]
    math_version: str = MATH_VERSION_MARKET_REGIME_V0
    _trial_regime: str = field(default=NO_REGIME, init=False, repr=False)
    _by_symbol: dict[str, str] = field(default_factory=dict, init=False, repr=False)

    async def refresh(self) -> str:
        """Recalcula el régimen agregado y el de cada símbolo desde las barras."""
        try:
            bars_by_symbol = await self.bars_provider() or {}
        except Exception:  # noqa: BLE001 — sin barras no hay régimen (fail-closed).
            logger.exception("auto_v2 regime refresh failed (regimen UNKNOWN)")
            self._trial_regime = NO_REGIME
            self._by_symbol = {}
            return self._trial_regime
        labels = {
            str(symbol): classify_market_regime(list(bars or []), math_version=self.math_version)
            for symbol, bars in bars_by_symbol.items()
        }
        self._by_symbol = labels
        self._trial_regime = aggregate_trial_regime(labels.values())
        return self._trial_regime

    def trial_regime(self) -> str:
        """Régimen de barras crudo (``trend_up``… o ``""``). Informativo/auditoría."""
        return self._trial_regime

    def by_symbol(self) -> Mapping[str, str]:
        """Etiqueta de barras POR SÍMBOLO del último ``refresh()`` (copia defensiva).

        Un símbolo ausente del mapa no está clasificado: el llamante debe tratarlo como
        ``UNKNOWN`` (fail-closed de ESE símbolo), nunca como un mercado benigno.
        """
        return dict(self._by_symbol)

    def loaded(self) -> bool:
        """``True`` si ESTA instancia ya leyó barras (``refresh()`` dejó etiquetas).

        El cortocircuito por barra del worker reutiliza el dato entre ticks, pero el
        runtime real recompone la fuente por sesión/tick: una instancia NUEVA llega
        vacía. Sin esta lectura, el turno reutilizado decidía con un mapa vacío
        (``entryRegime=UNKNOWN`` ⇒ todo vetado por ``regime_invalid``).
        """
        return bool(self._by_symbol)

    def regime_for(self, symbol: str | None) -> str:
        """Régimen operativo del símbolo (ADR-047); sin etiqueta ⇒ ``UNKNOWN``."""
        return map_trial_regime(self._by_symbol.get(str(symbol or "")))

    def __call__(self) -> str:
        """Régimen operativo AGREGADO cacheado (``BULL_TREND``… o ``UNKNOWN``).

        Declaración de contexto del tick. Desde ADR-047 **no** es el veto de entrada: el
        veto por instrumento lo resuelve ``regime_for``/``by_symbol``.
        """
        return map_trial_regime(self._trial_regime)


def _as_ohlcv_bar(raw: Any) -> Any | None:
    """Normaliza una barra a ``OhlcvBar`` (o ``None`` si no es utilizable).

    ``compute_atr`` accede por atributo; un ``Mapping`` (los seams de test del repo
    sirven dicts) se convierte aquí, explícitamente. Barra malformada ⇒ ``None``: el
    llamante la descarta y el ATR queda sin calcular, nunca inventado.
    """
    if hasattr(raw, "high") and hasattr(raw, "low") and hasattr(raw, "close"):
        return raw
    if not isinstance(raw, Mapping):
        return None
    try:
        from bolsa_domain.entities.ohlcv_bar import OhlcvBar  # noqa: PLC0415

        close = float(raw["close"])
        return OhlcvBar(
            timestamp=str(raw.get("timestamp") or raw.get("date") or ""),
            open=float(raw.get("open", close)),
            high=float(raw["high"]),
            low=float(raw["low"]),
            close=close,
            volume=int(raw.get("volume", 0) or 0),
        )
    except Exception:  # noqa: BLE001 — barra incompleta ⇒ no hay barra.
        return None


@dataclass
class AtrSource:
    """ATR real por símbolo respaldado por barras (as-of, determinista).

    V2.42 slice 2b (E2 · decisión D3). ``refresh()`` es la parte async (trae barras del
    universo y calcula el ATR de cada una); ``__call__()`` es la lectura SÍNCRONA del hot
    path, de modo que decidir no depende de I/O.

    Fail-closed: un fallo de lectura, barras insuficientes o un ATR no finito dejan el
    símbolo SIN valor ⇒ el llamante cae al fallback DECLARADO (``atr_source=fallback``) y
    con ``AUTO_ENGINE_SIM_V2_ATR_REQUIRED=1`` la candidata no entra. Nunca se inventa un
    ATR para poder abrir.

    Las barras se aceptan en las DOS formas que circulan por el repo (``OhlcvBar`` del
    repositorio y ``Mapping`` de los seams de test): ``compute_atr`` exige atributos, así
    que un mapping se CONVIERTE explícitamente. Sin esa conversión el ATR real quedaría
    mudo en cualquier camino que sirviera dicts —fail-closed, sí, pero indistinguible de
    "no hay barras"— y la reserva sintética parecería obligatoria sin serlo.
    """

    bars_provider: Callable[[], Awaitable[Mapping[str, Sequence[Any]]]]
    period: int = 14
    _atr_by_symbol: dict[str, float] = field(default_factory=dict, init=False, repr=False)

    async def refresh(self) -> int:
        """Recalcula el ATR por símbolo. Devuelve cuántos símbolos tienen ATR real."""
        try:
            bars_by_symbol = await self.bars_provider() or {}
        except Exception:  # noqa: BLE001 — sin barras no hay ATR (fail-closed).
            logger.exception("auto_v2 atr refresh failed (atr_source=missing)")
            self._atr_by_symbol = {}
            return 0
        computed: dict[str, float] = {}
        for symbol, bars in bars_by_symbol.items():
            rows = [bar for bar in (_as_ohlcv_bar(raw) for raw in (bars or [])) if bar is not None]
            if len(rows) < self.period + 1:
                continue
            try:
                series = compute_atr(rows, self.period)
            except Exception:  # noqa: BLE001 — barras malformadas ≠ ATR inventado.
                logger.debug("auto_v2_entry.refresh: ignorada excepcion (declarada, S110/S112)", exc_info=True)
                continue
            value = next((v for v in reversed(series) if v is not None), None)
            if value is None or value != value or value <= 0 or value in (float("inf"), float("-inf")):
                continue
            key = str(symbol or "").strip()
            if key:
                computed[key] = float(value)
        self._atr_by_symbol = computed
        return len(computed)

    def atr_for(self, symbol: str) -> float | None:
        """Lectura síncrona del ATR cacheado (``None`` si no hay dato verificable)."""
        return self._atr_by_symbol.get(str(symbol or "").strip())

    def loaded(self) -> bool:
        """``True`` si ESTA instancia ya calculó ATR (``refresh()`` dejó valores).

        Misma razón que ``DiscoveryRegimeSource.loaded``: el runtime real recompone la
        fuente por sesión/tick, así que el turno reutilizado no puede asumir que una
        instancia nueva trae dato (quedaba ``atr_source=missing`` toda la barra).
        """
        return bool(self._atr_by_symbol)

    def __call__(self, symbol: str) -> float | None:
        return self.atr_for(symbol)


def _observed_field(observed: Any, name: str) -> Any:
    """Lee un campo de una observación (dataclass, Mapping o atributo)."""
    if observed is None:
        return None
    if isinstance(observed, Mapping):
        return observed.get(name)
    return getattr(observed, name, None)


@dataclass
class CatalogTradeContextSource:
    """Contexto de cartera (sector + liquidez) respaldado por el catálogo.

    V2.40.1: es la pieza que convierte "no tengo dato" en un VETO en vez de en una
    entrada. ``refresh()`` es la parte async (UNA query por tick sobre el catálogo de
    instrumentos); ``context_for()`` es la lectura SÍNCRONA del hot path, de modo que
    decidir no depende de I/O. Un fallo de lectura deja el contexto vacío ⇒ el motor
    veta por ``sector_unknown``/``liquidity_unknown`` (jamás asume que el instrumento
    es operable "porque no se pudo comprobar").

    La frescura la aporta el propio dato (``observed_at`` = ``fetchedAt`` de los
    fundamentales) frente al ``as_of`` del tick: sin instantes parseables no se afirma
    antigüedad, pero tampoco se inventa un dato.
    """

    reader: Callable[[Sequence[str]], Awaitable[Mapping[str, Any]]]
    max_age_days: int = DEFAULT_MAX_AGE_DAYS
    _by_symbol: dict[str, Any] = field(default_factory=dict, init=False, repr=False)
    _as_of: str = field(default="", init=False, repr=False)

    async def refresh(self, symbols: Iterable[str], *, as_of: str = "") -> None:
        """Recarga el contexto de los símbolos del tick (una sola lectura)."""
        wanted = [str(s).strip() for s in symbols if str(s).strip()]
        self._as_of = as_of or ""
        self._by_symbol = {}
        if not wanted:
            return
        try:
            observed = await self.reader(wanted) or {}
        except Exception:  # noqa: BLE001 — sin catálogo no hay contexto (fail-closed).
            logger.exception("auto_v2 trade context read failed")
            return
        if isinstance(observed, Mapping):
            self._by_symbol = {
                str(symbol).strip(): value
                for symbol, value in observed.items()
                if str(symbol).strip()
            }

    def context_for(
        self,
        symbol: str,
        *,
        declared_sector: Any = None,
        liquidity_fallback: float | None = None,
        correlation: float | None = None,
        as_of: str = "",
    ) -> TradeContext:
        """Contexto de UN candidato: catálogo + lo declarado por la estrategia."""
        observed = self._by_symbol.get(str(symbol).strip())
        catalog_sector = _observed_field(observed, "sector")
        adv_usd = _observed_field(observed, "adv_usd")
        if adv_usd is None:
            adv_usd = liquidity_fallback
        observed_at = _observed_field(observed, "observed_at")
        return TradeContext.from_observation(
            sector_declared=declared_sector,
            sector_catalog=catalog_sector,
            adv_usd=adv_usd,
            correlation=correlation,
            observed_at=observed_at,
            as_of=as_of or self._as_of,
            max_age_days=self.max_age_days,
        )

    def known_sectors(
        self, symbols: Iterable[str], *, declared: Mapping[str, Any] | None = None
    ) -> dict[str, str]:
        """Sector por símbolo SOLO si su estado es ``KNOWN``.

        Es lo que alimenta el snapshot de la cartera: una posición cuyo sector no es
        fiable se omite del mapa (queda opaca) en vez de publicarse como si fuera
        verificable. Esa opacidad es justo lo que el motor detecta para no aumentar
        exposición sobre estado que no puede comprobar.
        """
        overrides = declared or {}
        out: dict[str, str] = {}
        for symbol in symbols:
            key = str(symbol).strip()
            if not key:
                continue
            context = self.context_for(key, declared_sector=overrides.get(key))
            if context.sector_is_known and context.sector:
                out[key] = context.sector
        return out


@dataclass
class EdgeReportSource:
    """Edge REAL por versión de estrategia (``EdgeReport`` persistido).

    V2.40.1: sustituye al antiguo ``default_edge = 0.9``, que convertía "la estrategia no
    declara edge" en "oportunidad excelente". Aquí el edge es un dato persistido y
    auditable (``EdgeReportRow.edge_score`` de la versión de estrategia), y su ausencia
    se propaga como ``None`` (el componente vale 0 y el motor veta).

    ``refresh()`` (async) precarga por tick las versiones observadas; ``edge_for()`` es la
    lectura síncrona del hot path. Un fallo deja el edge ausente, nunca inventado.
    """

    reader: Callable[[str, str | None], Awaitable[float | None]]
    _by_version: dict[str, float] = field(default_factory=dict, init=False, repr=False)

    async def refresh(
        self, strategy_versions: Iterable[str], *, account_id: str | None = None
    ) -> None:
        versions = sorted({str(v).strip() for v in strategy_versions if str(v).strip()})
        self._by_version = {}
        for version in versions:
            try:
                value = await self.reader(version, account_id)
            except Exception:  # noqa: BLE001 — sin edge no se inventa uno.
                logger.exception("auto_v2 edge report read failed version=%s", version)
                continue
            if value is None:
                continue
            try:
                number = float(value)
            except (TypeError, ValueError):
                continue
            if number != number:
                continue
            self._by_version[version] = min(1.0, max(0.0, number))

    def edge_for(self, strategy_version: str | None) -> float | None:
        key = str(strategy_version or "").strip()
        if not key:
            return None
        return self._by_version.get(key)


__all__ = [
    "V2_ENGINE_ENV",
    "CatalogTradeContextSource",
    "DiscoveryRegimeSource",
    "AtrSource",
    "EdgeReportSource",
    "SIGNAL_DISTINCT_STRATEGY_NOT_REPRESENTABLE",
    "SIGNAL_DUPLICATE",
    "SIGNAL_IDENTITY_MISSING",
    "SIGNAL_STALE",
    "SIGNAL_SUPERSEDED_BY_CANDIDATE",
    "AUTO_ENTRY_DIRECTION",
    "ActiveStrategyHold",
    "V2Signal",
    "V2TickPlan",
    "V2Tunables",
    "active_strategy_holds",
    "aggregate_trial_regime",
    "build_active_strategy_hold_journal_entry",
    "build_worker_snapshot",
    "candidate_key",
    "canonical_candidate_key",
    "auto_cycle_id",
    "auto_opportunity_id",
    "edge_from_package",
    "entry_decision_id",
    "entry_direction",
    "plan_v2_position_decision",
    "plan_v2_position_outcome",
    "plan_v2_tick",
    "position_manager_package",
    "regime_exit_only",
    "sector_from_package",
    "tunables_from_env",
    "v2_engine_enabled",
]

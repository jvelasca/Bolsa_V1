"""AUTO-1A / AUTO-1 — catálogo único de los reason codes de materialización, reserva y
no-gestión.

Un motivo de journal es un contrato de observabilidad: si el literal se escribe suelto en
varios sitios, deja de poder afirmarse nada sobre él (el audit-pack v2.40.4 ya trató
``TOP_N_EXCLUDED`` como "dueño del literal"). Este módulo es el dueño de los códigos que
introducen AUTO-1A y AUTO-1, junto a los ya existentes ``REGIME_EXIT``
(``position_manager``) y ``TOP_N_EXCLUDED`` (``opportunity_ranker``).

Tres familias:

* MATERIALIZACIÓN (AUTO-1A) — separan lo PEDIDO de lo APLICADO.
  ``fill_not_materialized``: la orden no movió dinero (ningún chunk aplicado).
  ``fill_partially_materialized``: parte de los chunks quedaron pendientes (``RETRY``) y
  solo lo aplicado es posición. ``exit_qty_over_position``: la venta aplicada excede la
  posición materializada (se declara y se aplana; jamás se inventa un corto).
* RESERVA (AUTO-1) — el ciclo de vida del compromiso. ``reservation_created``: la
  aprobación se materializó en reserva. ``reservation_released_fill`` /
  ``reservation_released_cancel`` / ``reservation_released_restart`` /
  ``reservation_released_rollback``: por qué dejó de consumir presupuesto.
  ``reservation_failed``: no se pudo reservar ⇒ la aprobación se degrada a veto (no existe
  aprobación sin reserva). ``reservation_unmeasurable``: el libro de reservas no es
  legible ⇒ aperturas vetadas (fail-closed). ``reservation_already_live``: ya hay una
  reserva viva para ese instrumento (de un tick anterior, aún sin fill) ⇒ no se apila un
  segundo compromiso sobre el mismo instrumento.
* NO-GESTIÓN (AUTO-1A) — el motor no pudo gestionar una posición viva. ``no_mark_data``:
  sin mark para ese instrumento en el tick. ``mark_rejected``: el ``PositionState`` rechazó
  el mark. ``decision_unavailable``: no se pudo construir la ``PositionDecision``.
* CICLO DE VIDA (AUTO-2) — el FSM explícito de la posición. Los literales de transición
  son dueño único de ``bolsa_analytics.cognitive.position_lifecycle`` (analytics no puede
  importar application: se re-exportan aquí para que el journal tenga una sola casa).
  ``stop_ratchet_applied`` / ``stop_ratchet_rejected``: el stop propuesto por un
  ``PROTECT`` se aplicó (o se rechazó por empeorar sin override auditado).
  ``protect_requested``: hubo intención de proteger sin efecto (nunca mudo).
  ``protection_missing`` / ``reconciliation_required`` / ``lifecycle_state_unverified``:
  la posición no tiene protección verificable y se declara, jamás se asume.

Ninguno de estos códigos es un "hold" silencioso: todos implican que hay algo que el
operador debe poder ver.

V2.42 slice 2c (cierre de `AUTO-2`) añade aquí la **etiqueta del día** del motivo de cierre
(`day_exit_reason`): el journal del día cuenta las salidas por su etiqueta
(`time_exit`/`thesis_exit`/`structural_stop`/...) y las que el decider cierra sin motivo de
protección se cuentan como `undeclared`, nunca como otra cosa.

V2.44 / AUTO-4 añade aquí los motivos del **optimizador de cartera** (``OPTIMIZER_REASONS``):
son la razón por la que una candidata del conjunto no entró en la combinación elegida
(``optimizer_not_selected`` o una infeasibilidad concreta) y la razón por la que el
optimizador no llegó a decidir (``optimizer_enumeration_cap_exceeded``). El literal vive en
``portfolio_optimizer`` (analytics) y se re-exporta aquí para el journal.

B-5 (cierre 2026-10-27) añade el vocabulario del **HOLD de la estrategia ACTIVE**
(``ACTIVE_HOLD_REASONS``): por qué la estrategia promovida no operó —señal apagada, sin
definición ejecutable, sin barras, evaluación fallida, sin señal o warmup insuficiente—. No son
vetos de mercado ni oportunidades: se publican con su propio evento
(``ACTIVE_STRATEGY_HOLD_EVENT``), que el censo de operabilidad no cuenta.
"""

from __future__ import annotations

from bolsa_analytics.cognitive.portfolio_optimizer import (
    OPTIMIZER_CAPITAL_EXCEEDED,
    OPTIMIZER_CORRELATION_EXCEEDED,
    OPTIMIZER_CORRELATION_UNKNOWN,
    OPTIMIZER_DRAWDOWN_BLOCKS_NEW_RISK,
    OPTIMIZER_ENUMERATION_CAP_EXCEEDED,
    OPTIMIZER_EXPECTED_VALUE_UNMEASURED,
    OPTIMIZER_LIQUIDITY_BELOW_MINIMUM,
    OPTIMIZER_LIQUIDITY_UNKNOWN,
    OPTIMIZER_NOT_SELECTED,
    OPTIMIZER_NOTIONAL_UNMEASURED,
    OPTIMIZER_RISK_UNMEASURED,
    OPTIMIZER_SECTOR_EXCEEDED,
    OPTIMIZER_SECTOR_UNMEASURED,
)
from bolsa_analytics.cognitive.position_lifecycle import (
    LIFECYCLE_RESOLUTION_MISSING,
    LIFECYCLE_STATE_UNVERIFIED,
    LIFECYCLE_TRANSITION_REJECTED,
)

# B-5 — el motivo de warmup lo posee el evaluador de presets del scan; se re-exporta aquí
# para que el HOLD de la ACTIVE no escriba el literal por su cuenta.
from bolsa_analytics.signals.preset_evaluability import WARMUP_INSUFFICIENT

NO_MARK_DATA = "no_mark_data"
POSITION_MARK_REJECTED = "mark_rejected"
POSITION_DECISION_UNAVAILABLE = "decision_unavailable"
FILL_NOT_MATERIALIZED = "fill_not_materialized"
FILL_PARTIALLY_MATERIALIZED = "fill_partially_materialized"
EXIT_QTY_OVER_POSITION = "exit_qty_over_position"
#: O-1 (cierre 2026-10-27) — el settlement LANZÓ: la orden quedó confirmada por el schedule
#: pero el apply no llegó a materializar nada. Antes sólo quedaba una línea de log, así que
#: el día no distinguía «no hubo fill» de «el fill falló». Es un motivo de MATERIALIZACIÓN
#: (la orden no quedó contabilizada), no un veto de entrada.
SETTLEMENT_FAILED = "settlement_failed"
#: R-2 (cierre 2026-10-26) — la cantidad de la fila NO está reconciliada con el libro.
#: Con más de un motor vivo sobre el mismo símbolo el total de la CUENTA no identifica a
#: esta fila: el cierre se permite (reducir no empeora el riesgo) pero se declara, porque
#: una fila históricamente inflada puede dimensionar la venta por encima de lo propio.
POSITION_ROW_UNRECONCILED = "position_row_unreconciled"

# AUTO-1 — ciclo de vida de una reserva (el compromiso explícito de una aprobación).
RESERVATION_CREATED = "reservation_created"
RESERVATION_RELEASED_FILL = "reservation_released_fill"
RESERVATION_RELEASED_CANCEL = "reservation_released_cancel"
RESERVATION_RELEASED_RESTART = "reservation_released_restart"
RESERVATION_RELEASED_ROLLBACK = "reservation_released_rollback"
RESERVATION_FAILED = "reservation_failed"
RESERVATION_UNMEASURABLE = "reservation_unmeasurable"
# AUTO-1b — no se apila un segundo compromiso sobre un instrumento ya reservado.
RESERVATION_ALREADY_LIVE = "reservation_already_live"

# P7 (auditoría .183) — otro PROCESO es el dueño del lease del motor: este runtime no
# conduce el turno. El motivo se declara en vez de dejar el ``idle`` por defecto.
LEASE_NOT_HELD = "lease_not_held"

# D-1 (auditoría 2) — handoff ESTUDIO → AUTO: la geometría que publicó el parte NO es
# ejecutable al precio VIVO del tick (mercado en/por debajo del stop, objetivo alcanzado o
# divergencia fuera de tolerancia). Veto de ENTRADA con motivo propio: sin él la orden se
# ejecutaba al precio vivo con el stop publicado encima del mercado.
PROPOSAL_PRICE_INVALID = "proposal_price_invalid"

# R1 (auditoría precio entrada/salida) — el hueco entre el precio de DECISIÓN (``close(B-1)``) y
# el de EJECUCIÓN (``open(B)``) supera ``max_entry_gap_atr``·ATR: el riesgo realmente asumido ya no
# es el presupuestado. Veto de ENTRADA con motivo propio.
ENTRY_GAP_EXCEEDED = "entry_gap_exceeded"
# AUTO-2 — FSM de la posición: ratchet de stop y degradación de protección.
STOP_RATCHET_APPLIED = "stop_ratchet_applied"
STOP_RATCHET_REJECTED = "stop_ratchet_rejected"
PROTECT_REQUESTED = "protect_requested"
PROTECTION_MISSING = "protection_missing"
RECONCILIATION_REQUIRED = "reconciliation_required"

# V2.42 slice 2b — cierre del ciclo de vida completo (E1/E3) y procedencia del ATR (E2).
# Son los motivos con los que el worker declara POR QUÉ se pidió salir (el ``primary_reason``
# en minúsculas del plan de salida: ``time_stop``/``thesis_invalidation``) y DE DÓNDE salió la
# geometría de riesgo. Sin ellos, una salida por tiempo o por tesis sería indistinguible de
# un ``EXIT_REQUESTED`` genérico en el journal.
TIME_EXIT = "time_exit"
THESIS_EXIT = "thesis_exit"
#: S-6 — para qué sirve el literal: el AUTO consultó F5 antes de emitir la salida. Es una
#: ATRIBUCIÓN de gestión (``exit_permission``), nunca un veto de entrada: la salida se emitió.
EXIT_PERMISSION = "exit_permission"
#: S-5 (cierre 2026-10-27) — la posición está VIVA en el libro pero AUTO **no la gestiona**:
#: no hay ``PositionState`` y la adopción no fue posible (sin base de coste / sin ATR). Antes
#: ``_v2_position_package`` devolvía ``None`` y el turno lo trataba como un ``hold_no_op``
#: benigno: la UI mostraba una posición abierta que ningún motor iba a vender, sin una sola
#: fila que lo dijera. El hecho es la CONSECUENCIA de una causa ya declarada
#: (``reconciliation_required``/``protection_missing``); aquí se declara el resultado: el
#: símbolo queda fuera de la gestión V2 y sólo una intervención humana lo devuelve.
POSITION_UNMANAGED = "position_unmanaged"
#: S-3 (cierre 2026-10-27) — hubo intención de salir y **no salió orden**. Antes el FSM
#: avanzaba a ``EXIT_PENDING`` al decidir (antes de los gates), así que un ``hold`` del
#: manager —p. ej. ``TIME_STOP`` degradado a ``REVIEW`` bajo reconciliación ``CRITICAL``—
#: dejaba la posición marcada como «salida pedida» sin ninguna venta emitida. Ahora
#: ``EXIT_PENDING`` sólo se sella cuando la orden sale de verdad y el caso contrario se
#: declara con este motivo: la posición conserva su estado real y el operador ve el porqué.
EXIT_NOT_EMITTED = "exit_not_emitted"
ATR_GEOMETRY = "atr_geometry"
#: Valores de ``atrSource`` (procedencia del ATR que construyó la geometría).
ATR_SOURCE_REAL = "real"
ATR_SOURCE_FALLBACK = "fallback"
ATR_SOURCE_MISSING = "missing"
ATR_SOURCES: frozenset[str] = frozenset(
    {ATR_SOURCE_REAL, ATR_SOURCE_FALLBACK, ATR_SOURCE_MISSING}
)

#: Etiqueta del motivo de cierre para el journal del DÍA (``SimJournalRow.reason``).
#: El ``primary_reason`` del plan de salida (el MISMO que atribuye la salida en el journal
#: rico) se traduce aquí al vocabulario del día: ``TIME_STOP`` -> ``time_exit`` y
#: ``THESIS_INVALIDATION`` -> ``thesis_exit``. La traducción es por motivo DECISORIO, así
#: que un stop-out (``STRUCTURAL_STOP``) NO se disfraza de salida por tesis. Un motivo no
#: catalogado se declara en minúsculas tal cual: nunca se inventa una etiqueta.
#: Fase 0 cartera AUTO — política servidor deshabilitada: no hay nuevas entradas BUY.
PORTFOLIO_AUTO_POLICY_DISABLED = "portfolio_auto_policy_disabled"
#: Política ilegible / store fallido: fail-closed, no se abren entradas.
PORTFOLIO_AUTO_POLICY_UNAVAILABLE = "portfolio_auto_policy_unavailable"
#: Preferencia de diversificación: se prioriza un nombre nuevo frente a aumentar uno abierto.
DIVERSIFY_PREFER_NEW_NAME = "diversify_prefer_new_name"
#: Fase 2 slice A — buy-freeze del bucle de realimentación: no hay nuevas entradas.
PORTFOLIO_BUY_FROZEN = "portfolio_buy_frozen"
#: Estado de feedback ilegible / rehidratación fallida: fail-closed.
PORTFOLIO_AUTO_FEEDBACK_UNAVAILABLE = "portfolio_auto_feedback_unavailable"
#: Peso de feedback presente pero ``max_risk_per_trade_pct`` es ``None`` ⇒ no escala.
PORTFOLIO_FEEDBACK_WEIGHT_NOOP = "portfolio_feedback_weight_noop"
#: Fase 1 · cupo BUY día EUR agotado (solo nuevas entradas).
PORTFOLIO_BUY_DAY_BUDGET_EXCEEDED = "portfolio_buy_day_budget_exceeded"
#: Fase 1 · cupo BUY semana EUR agotado (solo nuevas entradas).
PORTFOLIO_BUY_WEEK_BUDGET_EXCEEDED = "portfolio_buy_week_budget_exceeded"
#: Cupo día/semana activo pero el gasto no se pudo medir: fail-closed.
PORTFOLIO_BUY_BUDGET_UNMEASURED = "portfolio_buy_budget_unmeasured"

DAY_EXIT_REASON_UNDECLARED = "undeclared"
_DAY_EXIT_REASON_BY_PRIMARY: dict[str, str] = {
    "TIME_STOP": TIME_EXIT,
    "THESIS_INVALIDATION": THESIS_EXIT,
    "STRUCTURAL_STOP": "structural_stop",
    "PORTFOLIO_RISK": "portfolio_risk",
    "TARGET_1": "target_1",
    "TARGET_2": "target_2",
    "TRAIL": "trail",
    "MANUAL": "manual",
    # V2.44 — exits del gobernador: el día distingue una liquidación de riesgo
    # (``RISK_EXIT``), una salida por régimen (``REGIME_EXIT``) y un halt
    # (``KILL_SWITCH``) de un stop o de un objetivo. Sin estas entradas el motivo
    # quedaría en minúsculas por defecto y el agregado del día lo perdería.
    "RISK_EXIT": "risk_exit",
    "REGIME_EXIT": "regime_exit",
    "KILL_SWITCH": "kill_switch",
}

#: Vocabulario PÚBLICO de motivos de SALIDA (los valores del mapa decisorio del día). Son
#: ATRIBUCIONES de una posición viva (por qué se pidió salir), NO vetos de entrada: un lector
#: de la operabilidad (``market_operability``) los importa de su dueño en vez de duplicarlos,
#: para no contarlos como vetos. Derivado del mapa único ``_DAY_EXIT_REASON_BY_PRIMARY``.
DAY_EXIT_REASONS: frozenset[str] = frozenset(_DAY_EXIT_REASON_BY_PRIMARY.values())


def day_exit_reason(primary_reason: str | None) -> str:
    """Etiqueta del día para el motivo de cierre (``""`` si no hay motivo decisorio)."""
    raw = str(primary_reason or "").strip()
    if not raw:
        return ""
    key = raw.upper()
    return _DAY_EXIT_REASON_BY_PRIMARY.get(key, key.lower())


# Motivos con los que ``PositionManagerSkip`` declara una gestión no realizada.
POSITION_SKIP_REASONS: frozenset[str] = frozenset(
    {POSITION_MARK_REJECTED, POSITION_DECISION_UNAVAILABLE}
)

# Motivos de materialización: la orden no quedó contabilizada como posición.
MATERIALIZATION_REASONS: frozenset[str] = frozenset(
    {
        FILL_NOT_MATERIALIZED,
        FILL_PARTIALLY_MATERIALIZED,
        EXIT_QTY_OVER_POSITION,
        SETTLEMENT_FAILED,
    }
)

# AUTO-1 — motivos del ciclo de vida de una reserva.
RESERVATION_REASONS: frozenset[str] = frozenset(
    {
        RESERVATION_CREATED,
        RESERVATION_RELEASED_FILL,
        RESERVATION_RELEASED_CANCEL,
        RESERVATION_RELEASED_RESTART,
        RESERVATION_RELEASED_ROLLBACK,
        RESERVATION_FAILED,
        RESERVATION_UNMEASURABLE,
        RESERVATION_ALREADY_LIVE,
    }
)

# AUTO-2 — motivos del FSM de la posición (ratchet, protección y degradación).
POSITION_LIFECYCLE_REASONS: frozenset[str] = frozenset(
    {
        STOP_RATCHET_APPLIED,
        STOP_RATCHET_REJECTED,
        PROTECT_REQUESTED,
        PROTECTION_MISSING,
        RECONCILIATION_REQUIRED,
        LIFECYCLE_TRANSITION_REJECTED,
        LIFECYCLE_STATE_UNVERIFIED,
        LIFECYCLE_RESOLUTION_MISSING,
        TIME_EXIT,
        THESIS_EXIT,
        EXIT_NOT_EMITTED,
        ATR_GEOMETRY,
        # S-6: la consulta de F5 acompaña a una salida EMITIDA ⇒ atribución de gestión.
        EXIT_PERMISSION,
        # S-5: la posición que AUTO no puede gestionar se declara (consecuencia, no veto).
        POSITION_UNMANAGED,
    }
)

#: Códigos que el journal V2 estampa en eventos de **GESTIÓN DE POSICIÓN** (nunca en una
#: decisión de ENTRADA): son ATRIBUCIONES de una posición viva (por qué se protegió, se redujo o
#: no se pudo gestionar) y hitos de materialización/reserva, NO vetos de entrada. El lector de la
#: operabilidad los publica por su canal propio y **jamás** los cuenta como vetos (``P3-6``/``H-1``).
#:
#: Se compone de los miembros **explícitos** de cada familia: NO se une ``RESERVATION_REASONS``
#: entero, porque contiene vetos de entrada REALES (``reservation_failed`` — ya en
#: ``VETO_BUCKET_BY_REASON`` — y ``reservation_unmeasurable``/``reservation_already_live``, que son
#: aperturas vetadas fail-closed). Meterlos aquí los descatalogaría como "no-veto".
POSITION_ATTRIBUTION_REASONS: frozenset[str] = frozenset(
    {
        *POSITION_LIFECYCLE_REASONS,
        *MATERIALIZATION_REASONS,
        *POSITION_SKIP_REASONS,
        NO_MARK_DATA,
        RESERVATION_CREATED,
        RESERVATION_RELEASED_FILL,
        RESERVATION_RELEASED_CANCEL,
        RESERVATION_RELEASED_RESTART,
        RESERVATION_RELEASED_ROLLBACK,
    }
)

# V2.45/AUTO-5 — estados FINALES del embudo de oportunidades (``V2.47``/AUTO-7 adelanta aquí
# su vocabulario para poder certificarlo desde ya). Cada oportunidad del día termina en
# EXACTAMENTE uno de los cuatro, y los tres no-operados llevan motivo: `seen == traded +
# rejected + expired + missed`. La casa única del literal es este módulo, de modo que el
# productor (``auto_v2_entry``) y el agregador (``auto_daily_journal``) no puedan divergir.
OPPORTUNITY_TRADED = "traded"
OPPORTUNITY_REJECTED = "rejected"
OPPORTUNITY_EXPIRED = "expired"
OPPORTUNITY_MISSED = "missed"
OPPORTUNITY_STATUSES: frozenset[str] = frozenset(
    {OPPORTUNITY_TRADED, OPPORTUNITY_REJECTED, OPPORTUNITY_EXPIRED, OPPORTUNITY_MISSED}
)

# V2.45/AUTO-5 — disciplina de medición: un agregado que NO se pudo medir se declara
# (``unmeasured``), jamás se publica como ``0`` (que se leería como "coste cero").
OPPORTUNITY_COST_UNMEASURED = "opportunity_cost_unmeasured"
MAE_MFE_UNMEASURED = "mae_mfe_unmeasured"

# V2.48/AUTO-8 — Adaptive AUTO: una candidata cuya estrategia está PAUSADA por la rotación
# adaptativa se descarta antes del ranking con este motivo. El motivo DE LA pausa
# (``adaptive_strategy_unhealthy``/``adaptive_strategy_regime_risk``) viaja en el detalle
# del journal; este literal es el del no-trade observable (el operador ve QUÉ se pausó y
# el detalle dice POR QUÉ). La casa única del literal es este módulo.
ADAPTIVE_STRATEGY_PAUSED = "adaptive_strategy_paused"

# B-5 (cierre 2026-10-27) — por qué la estrategia ACTIVE **no operó** cuando ya está cargada
# en el hot path. La ACTIVE necesita dos flags (``AUTO_ENGINE_SIM_ACTIVE_STRATEGY`` y
# ``..._ACTIVE_STRATEGY_SIGNAL``); sin el segundo el decisor devolvía ``HOLD`` y NADA lo
# declaraba, así que «no operó» y «no quiso operar» eran la misma fila (y ninguna de las dos
# existía). Estos códigos son la declaración de un HOLD **explicable por configuración o por
# datos**, no un veto de mercado: se publican con su propio evento
# (``ACTIVE_STRATEGY_HOLD_EVENT``) y no engordan el censo de vetos de entrada.
ACTIVE_SIGNAL_DISABLED = "active_signal_disabled"
ACTIVE_NO_EXECUTABLE = "no_executable"
ACTIVE_NO_SNAPSHOT = "no_snapshot"
#: La evaluación LANZÓ: no se sabe si había señal. Se declara, no se disfraza de ``no_signal``.
ACTIVE_EVALUATION_FAILED = "evaluation_failed"
#: La señal SÍ se evaluó y no dijo nada: el HOLD legítimo (el que no necesita explicación).
ACTIVE_NO_SIGNAL = "no_signal"
#: El warmup del preset **no se pudo medir** ni con la sonda: la ventana no se puede
#: dimensionar y la ACTIVE falla cerrado declarándolo. Es distinto de
#: ``warmup_insufficient`` (se midió y la ventana no llega): aquí no hay número que exigir,
#: así que subir barras a ciegas sería inventar una ventana.
ACTIVE_WARMUP_UNMEASURABLE = "warmup_unmeasurable"
#: ADR-048 — el LIBRO no se pudo leer: no se sabe si hay posición abierta. Sin libro no se
#: compra (podría doblar una posición existente) y no se vende (podría vender lo que no hay).
#: Es fail-closed declarado, distinto de ``no_snapshot`` (faltan BARRAS, no libro).
ACTIVE_GATED_UNAVAILABLE = "gated_unavailable"
#: S8 (auditoría .183) — la ventana no trae el dato que EXIGE la definición: la estrategia
#: usa ATR/CCI/Stochastic/Donchian/ADX/SuperTrend/Ichimoku/VWAP/OBV/MFI sobre barras
#: close-only (``open = high = low = close``, ``volume = 0``). El indicador devolvería un
#: número con la forma correcta y el significado inventado, así que no se abre con él. Es
#: un HOLD de DATOS, no de señal: `no_signal` diría que se evaluó y no hubo nada.
#: El detalle de qué falta (rango o volumen) viaja en el ``memo`` del paquete.
ACTIVE_INSUFFICIENT_DATA = "insufficient_data"

#: Vocabulario CERRADO de motivos de HOLD de la ACTIVE. ``warmup_insufficient`` se importa de
#: su dueño (el evaluador de presets del scan) para no duplicar el literal: la ventana que no
#: alcanza el warmup es la misma causa en las dos capas.
ACTIVE_HOLD_REASONS: frozenset[str] = frozenset(
    {
        ACTIVE_SIGNAL_DISABLED,
        ACTIVE_NO_EXECUTABLE,
        ACTIVE_NO_SNAPSHOT,
        ACTIVE_EVALUATION_FAILED,
        ACTIVE_NO_SIGNAL,
        ACTIVE_WARMUP_UNMEASURABLE,
        ACTIVE_GATED_UNAVAILABLE,
        ACTIVE_INSUFFICIENT_DATA,
        WARMUP_INSUFFICIENT,
    }
)

#: Evento del spine durable con el que la ACTIVE declara su HOLD. Es DISTINTO de
#: ``auto_entry_decision`` a propósito: una estrategia que no evaluó ninguna entrada no es una
#: oportunidad vetada, y el censo de operabilidad (``market_operability``) sólo cuenta aquel
#: evento. Así el motivo es visible sin inflar ``vetoCounted``.
ACTIVE_STRATEGY_HOLD_EVENT = "auto_active_strategy_hold"

# V2.44/AUTO-4 — motivos del optimizador de cartera: por qué una candidata del conjunto no
# entró en la combinación elegida (``optimizer_not_selected`` o una infeasibilidad concreta)
# o por qué el optimizador no llegó a decidir (``optimizer_enumeration_cap_exceeded``).
OPTIMIZER_REASONS: frozenset[str] = frozenset(
    {
        OPTIMIZER_NOT_SELECTED,
        OPTIMIZER_EXPECTED_VALUE_UNMEASURED,
        OPTIMIZER_NOTIONAL_UNMEASURED,
        OPTIMIZER_RISK_UNMEASURED,
        OPTIMIZER_CORRELATION_UNKNOWN,
        OPTIMIZER_CORRELATION_EXCEEDED,
        OPTIMIZER_LIQUIDITY_UNKNOWN,
        OPTIMIZER_LIQUIDITY_BELOW_MINIMUM,
        OPTIMIZER_CAPITAL_EXCEEDED,
        OPTIMIZER_SECTOR_UNMEASURED,
        OPTIMIZER_SECTOR_EXCEEDED,
        OPTIMIZER_DRAWDOWN_BLOCKS_NEW_RISK,
        OPTIMIZER_ENUMERATION_CAP_EXCEEDED,
    }
)

__all__ = [
    "ACTIVE_EVALUATION_FAILED",
    "ACTIVE_GATED_UNAVAILABLE",
    "ACTIVE_HOLD_REASONS",
    "ACTIVE_INSUFFICIENT_DATA",
    "ACTIVE_NO_EXECUTABLE",
    "ACTIVE_NO_SIGNAL",
    "ACTIVE_NO_SNAPSHOT",
    "ACTIVE_SIGNAL_DISABLED",
    "ACTIVE_STRATEGY_HOLD_EVENT",
    "ACTIVE_WARMUP_UNMEASURABLE",
    "ADAPTIVE_STRATEGY_PAUSED",
    "ATR_GEOMETRY",
    "ATR_SOURCES",
    "ATR_SOURCE_FALLBACK",
    "ATR_SOURCE_MISSING",
    "ATR_SOURCE_REAL",
    "DAY_EXIT_REASON_UNDECLARED",
    "DAY_EXIT_REASONS",
    "DIVERSIFY_PREFER_NEW_NAME",
    "EXIT_NOT_EMITTED",
    "EXIT_PERMISSION",
    "EXIT_QTY_OVER_POSITION",
    "FILL_NOT_MATERIALIZED",
    "FILL_PARTIALLY_MATERIALIZED",
    "LIFECYCLE_RESOLUTION_MISSING",
    "LIFECYCLE_STATE_UNVERIFIED",
    "LIFECYCLE_TRANSITION_REJECTED",
    "MAE_MFE_UNMEASURED",
    "MATERIALIZATION_REASONS",
    "NO_MARK_DATA",
    "OPPORTUNITY_COST_UNMEASURED",
    "OPPORTUNITY_EXPIRED",
    "OPPORTUNITY_MISSED",
    "OPPORTUNITY_REJECTED",
    "OPPORTUNITY_STATUSES",
    "OPPORTUNITY_TRADED",
    "OPTIMIZER_CAPITAL_EXCEEDED",
    "OPTIMIZER_CORRELATION_EXCEEDED",
    "OPTIMIZER_CORRELATION_UNKNOWN",
    "OPTIMIZER_DRAWDOWN_BLOCKS_NEW_RISK",
    "OPTIMIZER_ENUMERATION_CAP_EXCEEDED",
    "OPTIMIZER_EXPECTED_VALUE_UNMEASURED",
    "OPTIMIZER_LIQUIDITY_BELOW_MINIMUM",
    "OPTIMIZER_LIQUIDITY_UNKNOWN",
    "OPTIMIZER_NOT_SELECTED",
    "OPTIMIZER_NOTIONAL_UNMEASURED",
    "OPTIMIZER_REASONS",
    "OPTIMIZER_RISK_UNMEASURED",
    "OPTIMIZER_SECTOR_EXCEEDED",
    "OPTIMIZER_SECTOR_UNMEASURED",
    "POSITION_ATTRIBUTION_REASONS",
    "POSITION_DECISION_UNAVAILABLE",
    "POSITION_LIFECYCLE_REASONS",
    "POSITION_MARK_REJECTED",
    "POSITION_ROW_UNRECONCILED",
    "POSITION_SKIP_REASONS",
    "POSITION_UNMANAGED",
    "PORTFOLIO_AUTO_POLICY_DISABLED",
    "PORTFOLIO_AUTO_POLICY_UNAVAILABLE",
    "PORTFOLIO_AUTO_FEEDBACK_UNAVAILABLE",
    "PORTFOLIO_BUY_FROZEN",
    "PORTFOLIO_BUY_DAY_BUDGET_EXCEEDED",
    "PORTFOLIO_BUY_WEEK_BUDGET_EXCEEDED",
    "PORTFOLIO_BUY_BUDGET_UNMEASURED",
    "PORTFOLIO_FEEDBACK_WEIGHT_NOOP",
    "PROPOSAL_PRICE_INVALID",
    "ENTRY_GAP_EXCEEDED",
    "PROTECTION_MISSING",
    "PROTECT_REQUESTED",
    "RECONCILIATION_REQUIRED",
    "RESERVATION_ALREADY_LIVE",
    "RESERVATION_CREATED",
    "RESERVATION_FAILED",
    "RESERVATION_REASONS",
    "RESERVATION_RELEASED_CANCEL",
    "RESERVATION_RELEASED_FILL",
    "RESERVATION_RELEASED_RESTART",
    "RESERVATION_RELEASED_ROLLBACK",
    "RESERVATION_UNMEASURABLE",
    "SETTLEMENT_FAILED",
    "STOP_RATCHET_APPLIED",
    "STOP_RATCHET_REJECTED",
    "THESIS_EXIT",
    "TIME_EXIT",
    "WARMUP_INSUFFICIENT",
    "day_exit_reason",
]

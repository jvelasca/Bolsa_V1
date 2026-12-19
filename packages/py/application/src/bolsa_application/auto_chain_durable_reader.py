"""Evidencia funcional AUTO por valor de ESTUDIO — lector durable de la cadena de 9 etapas.

Qué cierra
----------
El monitor canónico (``auto_operational_monitor``) **ya** sabe leer las NUEVE etapas
(``SIGNAL → TOP_N → RISK → RESERVATION → ORDER → FILL → PROTECTION → SETTLEMENT →
CYCLE_CLOSED``) desde los hechos durables. Pero el **artefacto** DÍA-D (``v2_89``) y la
evidencia por valor solo proyectaban **cuatro** de esas etapas en el lado EJECUTADO
(``RESERVATION``/``FILL``/``PROTECTION``/``CYCLE_CLOSED``) y declaraban ``SIGNAL``/``TOP_N``/
``RISK``/``ORDER``/``SETTLEMENT`` como huecos.

Este módulo es el **lector ÚNICO** que proyecta la cadena COMPLETA por ciclo sobre
``read_operational_monitor`` (sin reimplementar el motor ni un segundo FIFO de P&L) y la
compone **por valor de ESTUDIO**, contrastando la estrategia **EJECUTADA** (identidad que el
ciclo sella: ``strategyPresetKey``/``strategyVersion``) con la **MEJOR PUNTUADA** del selector
cross-asset (foto durable ``top3_opportunities``).

Reglas duras (idénticas a la casa)
----------------------------------
* Un paso SIN traza durable se declara ``None`` (hueco); **jamás** un ``0`` (un ``0`` sería
  una medición: "no pasó nada", que no es lo mismo que "no lo sé").
* La identidad de la estrategia EJECUTADA se LEE del hecho durable del ciclo; nunca se
  infiere del ranking. Sin identidad declarada se viaja ``None`` (la UI dice «Sin dato»).
* Read-only: solo ``SELECT``. No escribe en la BD ni sintetiza pasos.

Camino obligatorio: ``DOMAIN EVENT → PERSISTED OPERATIONAL STATE → CANONICAL DTO → UI``.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

from bolsa_analytics.cognitive.measurement import (
    MEASUREMENT_COMPLETE,
    MEASUREMENT_PARTIAL,
    MEASUREMENT_UNKNOWN,
    MeasurementStatus,
)
from bolsa_application.auto_operational_monitor import (
    OPERATIONAL_STEPS,
    STEP_ABSENT,
    STEP_PENDING,
    STEP_REACHED,
    STEP_UNKNOWN,
    read_operational_monitor,
)
from bolsa_application.cycle_pnl_policy import is_current_policy
from bolsa_application.dia_d_cycle_verification import (
    DiaDCycleFacts,
    build_dia_d_cycle_verification_draft,
)

#: Resolutores canónicos del informe por valor de ESTUDIO (fuente única): se reutilizan tal cual
#: para no re-derivar ni la clave canónica del ciclo ni la identidad única/AMBIGUA del valor.
#: Se importan por su nombre de módulo (privados de ``estudio_audit``) porque el plan de la
#: evidencia exige REUTILIZAR ese resolutor, no duplicarlo.
from bolsa_application.estudio_audit import (
    _cycles_for_symbol,
    _strategy_for_symbol,
)
from bolsa_application.estudio_daily_proposals import (
    ADOPTION_ABSENT_NOT_PROPOSED,
    ADOPTION_ABSENT_UNMEASURED,
    ADOPTION_EXACT,
    ADOPTION_MISMATCH,
    proposal_identity_matches,
)

logger = logging.getLogger(__name__)

#: Motivo declarado cuando las propuestas (``058``) NO se pudieron leer. Un fallo de lectura
#: del parte no es «este ciclo no nació de una propuesta»: es un hueco, y se rotula como tal.
DAILY_PROPOSALS_UNREADABLE = "proposals_unreadable"

#: Motivo declarado cuando las verificaciones DÍA-D no se pudieron leer.
DIA_D_UNREADABLE = "dia_d_unreadable"

__all__ = [
    "CANONICAL_STEPS",
    "DAILY_PROPOSALS_UNREADABLE",
    "DIA_D_UNREADABLE",
    "DailyProposalsRead",
    "DiaDVerificationsRead",
    "STEP_ABSENT",
    "STEP_PENDING",
    "STEP_REACHED",
    "STEP_UNKNOWN",
    "best_scored_asset",
    "build_chain_evidence_artifact",
    "chain_gaps",
    "dia_d_link",
    "executed_identity",
    "executed_rank",
    "executed_vs_dia_d",
    "pnl_reconciliation",
    "read_dia_d_verifications",
    "read_daily_proposals",
    "read_estudio_chain_evidence",
    "resolve_cycle_attribution",
    "read_top3_snapshot",
    "read_top3_snapshots",
    "resolve_dia_d_cycle_facts",
    "resolve_executed_vs_best",
    "selector_winner",
    "snapshot_as_of",
    "snapshot_for_day",
    "value_strategy",
]

#: Cadena canónica (misma tupla que el monitor: fuente única, no se duplica).
CANONICAL_STEPS: tuple[str, ...] = OPERATIONAL_STEPS


@dataclass(frozen=True, slots=True)
class DailyProposalsRead:
    """Resultado TIPADO de la lectura de propuestas del parte (``058``).

    ``read=False`` distingue «no se pudo leer» de «la cuenta no tiene propuestas»: sin esta
    distinción un fallo transitorio de BD (o un esquema sin ``058``) se publicaba como
    ``not_proposed``, la afirmación CONTRARIA al hueco real.
    """

    rows: tuple[dict[str, Any], ...] = ()
    read: bool = True
    reason: str | None = None


@dataclass(frozen=True, slots=True)
class DiaDVerificationsRead:
    """Resultado TIPADO de la lectura de verificaciones DÍA-D, indexado por ``cycleId``.

    ``read=False`` declara que el eslabón no se pudo medir; ``by_cycle={}`` con ``read=True``
    significa «no hay verificación», que es información distinta.
    """

    by_cycle: dict[str, dict[str, Any]]
    read: bool = True
    reason: str | None = None


#: Claves de hecho del paso ``TOP_N`` que declaran el puesto y el score del ciclo.
_RANK_KEY = "rank"
_SCORE_KEY = "score"

#: Quantum del DINERO (``NUMERIC(18, 6)`` en el ledger): la conciliación de P&L se exige
#: EXACTA al quantum representable del dinero, no a la aritmética interna de mayor precisión.
_MONEY = Decimal("0.000001")


def _steps_index(cycle: Mapping[str, Any] | None) -> dict[str, Mapping[str, Any]]:
    if not isinstance(cycle, Mapping):
        return {}
    return {
        str(step.get("id")): step
        for step in (cycle.get("steps") or [])
        if isinstance(step, Mapping) and step.get("id")
    }


def _fact_value(step: Mapping[str, Any] | None, key: str) -> Any:
    if not isinstance(step, Mapping):
        return None
    for fact in step.get("facts") or []:
        if isinstance(fact, Mapping) and str(fact.get("key")) == key:
            return fact.get("value")
    return None


def _step_state(step: Mapping[str, Any] | None) -> str:
    if not isinstance(step, Mapping):
        return STEP_UNKNOWN
    state = step.get("state")
    return str(state) if state else STEP_UNKNOWN


def project_cycle_steps(cycle: Mapping[str, Any] | None) -> dict[str, Any]:
    """Proyección por paso de la cadena: ``1`` si el hecho durable lo enciende, ``None`` si no.

    Es la reducción COMPARABLE y honesta del lado EJECUTADO: ``1`` = hay hecho durable que
    sostiene la etapa; ``None`` = hueco declarado. Nunca ``0`` (que afirmaría "no ocurrió" sin
    evidencia). El estado crudo (``reached``/``unknown``/``absent``/``pending``) y la nota se
    exponen aparte en ``detail`` para no perder información.
    """
    index = _steps_index(cycle)
    return {
        step: (1 if _step_state(index.get(step)) == STEP_REACHED else None)
        for step in CANONICAL_STEPS
    }


def chain_gaps(cycle: Mapping[str, Any] | None) -> dict[str, Any]:
    """Etapas encendidas y no encendidas (con su estado) del ciclo. Sin ``unknown`` silencioso."""
    index = _steps_index(cycle)
    reached: list[str] = []
    not_reached: dict[str, str] = {}
    for step in CANONICAL_STEPS:
        state = _step_state(index.get(step))
        if state == STEP_REACHED:
            reached.append(step)
        else:
            not_reached[step] = state
    return {
        "reached": reached,
        "notReached": not_reached,
        "complete": not not_reached,
        "steps": len(CANONICAL_STEPS),
    }


def _positive_int(value: Any) -> int | None:
    """Entero ``> 0`` de un valor cuantificable; ``None`` si no lo es (nunca ``0``)."""
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def _identity_measurement(*, preset_measured: bool, version_measured: bool) -> MeasurementStatus:
    """Estado de medición de la IDENTIDAD ESTRATÉGICA (preset + versión) en tri-estado.

    ``COMPLETE`` = se pudieron contrastar **los dos** términos de la identidad; ``PARTIAL`` =
    solo uno; ``UNKNOWN`` = ninguno. La distinción no es cosmética: ``COMPLETE`` se lee como
    «la identidad está medida», y declararlo con medio término afirmaría una cobertura que no
    existe. Un valor ausente **nunca** se convierte en ``False`` ni en coincidencia; el hueco
    se declara.
    """
    if preset_measured and version_measured:
        return MEASUREMENT_COMPLETE
    if preset_measured or version_measured:
        return MEASUREMENT_PARTIAL
    return MEASUREMENT_UNKNOWN


def executed_rank(cycle: Mapping[str, Any] | None) -> int | None:
    """Puesto de la estrategia EJECUTADA en el ranking del valor, o ``None`` (hueco).

    Se lee del hecho durable ``TOP_N`` del ciclo (``payload.rank``). Sin él la ausencia se
    declara; nunca se asume ``1``.
    """
    index = _steps_index(cycle)
    return _positive_int(_fact_value(index.get("TOP_N"), _RANK_KEY))


def executed_identity(cycle: Mapping[str, Any] | None) -> dict[str, Any]:
    """Identidad de la estrategia EJECUTADA sellada por el ciclo (o huecos declarados).

    ``source`` distingue de dónde salió cada campo para que el auditor sepa que NO es una
    inferencia del ranking: la identidad exacta (``strategyPresetKey``) y el sello opaco
    (``strategyVersion``) vienen del hecho durable del ciclo.
    """
    if not isinstance(cycle, Mapping):
        return {
            "strategyPresetKey": None,
            "strategyVersion": None,
            "rank": None,
            "score": None,
            "measurement": MEASUREMENT_UNKNOWN,
        }
    preset = cycle.get("strategyPresetKey")
    version = cycle.get("strategyVersion")
    preset_text = str(preset).strip() if preset is not None else ""
    version_text = str(version).strip() if version is not None else ""
    rank = executed_rank(cycle)
    score = _fact_value(_steps_index(cycle).get("TOP_N"), _SCORE_KEY)
    # La identidad se mide sobre lo DECLARADO (preset/versión). El puesto es un hecho
    # SEPARADO: medirlo no completa la identidad, pero sí la deja en ``PARTIAL`` porque el
    # bloque publica algo medido y algo no medido. ``COMPLETE`` exige los dos términos.
    measurement = _identity_measurement(
        preset_measured=bool(preset_text),
        version_measured=bool(version_text),
    )
    if measurement == MEASUREMENT_UNKNOWN and rank is not None:
        measurement = MEASUREMENT_PARTIAL
    return {
        "strategyPresetKey": preset_text or None,
        "strategyVersion": version_text or None,
        "rank": rank,
        "score": score,
        "measurement": measurement,
    }


def best_scored_asset(
    snapshot: Mapping[str, Any] | None,
) -> dict[str, Any] | None:
    """Mejor oportunidad PUNTUADA del selector cross-asset (fila de ``rank == 1``), o ``None``.

    Se lee de la foto durable ``top3_opportunities`` (una por barra). Es la referencia de
    "mejor puntuada"; **no** es la ejecutada (esa la declara el ciclo). ``None`` si el snapshot
    no trae la fila de rank 1: la ausencia se declara, no se inventa.
    """
    if not isinstance(snapshot, Mapping):
        return None
    rows = snapshot.get("rows")
    if not isinstance(rows, Sequence):
        return None
    for row in rows:
        if not isinstance(row, Mapping):
            continue
        if _positive_int(row.get("rank")) == 1:
            return dict(row)
    return None


def resolve_executed_vs_best(
    *,
    executed: Mapping[str, Any] | None,
    best_scored: Mapping[str, Any] | None,
) -> dict[str, Any]:
    """Veredicto ``executed vs best scored`` con la doctrina ``UNKNOWN ≠ 0``.

    Distingue dos ángulos que el usuario no debe confundir:

    * ``executedIsTopRanked`` — la estrategia EJECUTADA del ciclo era la de **mejor puesto del
      ranking del valor** (``rank == 1`` en el hecho durable). ``True``/``False``/``None`` (sin
      ``rank`` declarado no se puede afirmar).
    * ``executedIsBestScoredAsset`` — el instrumento del ciclo es el **activo mejor puntuado**
      del selector cross-asset (``top3_opportunities`` rank 1). ``True``/``False``/``None`` (sin
      foto durable, hueco).

    Nunca se afirma ``False`` sin término de comparación (mismo criterio que el emparejamiento
    exacto de ``auto-operation-strategy.ts``): un hueco es ``None``/"no se puede emparejar".
    """
    executed_map = executed if isinstance(executed, Mapping) else {}
    rank = executed_map.get("rank")
    executed_is_top_ranked: bool | None
    if isinstance(rank, int) and rank > 0:
        executed_is_top_ranked = rank == 1
    else:
        executed_is_top_ranked = None

    instrument_id = executed_map.get("instrumentId")
    instrument_text = str(instrument_id).strip() if instrument_id is not None else ""
    best_asset = best_scored.get("assetId") if isinstance(best_scored, Mapping) else None
    best_text = str(best_asset).strip() if best_asset is not None else ""
    if instrument_text and best_text:
        executed_is_best_scored_asset: bool | None = instrument_text == best_text
    else:
        executed_is_best_scored_asset = None

    # V2.88.153 — identidad de la estrategia MEJOR PUNTUADA. Desde la migración 057 la foto
    # durable del TOP3 sella el preset/versión del candidato ganador; antes era ``NULL``. El
    # emparejamiento exige AMBOS términos: sin uno, el veredicto es un hueco declarado
    # (``None``), nunca una coincidencia ni una divergencia inventadas.
    best_preset = (
        str(best_scored.get("strategyPresetKey") or "").strip()
        if isinstance(best_scored, Mapping)
        else ""
    )
    best_version = (
        str(best_scored.get("strategyVersion") or "").strip()
        if isinstance(best_scored, Mapping)
        else ""
    )
    executed_preset = str(executed_map.get("strategyPresetKey") or "").strip()
    executed_version = str(executed_map.get("strategyVersion") or "").strip()
    preset_match: bool | None = (
        executed_preset == best_preset if (executed_preset and best_preset) else None
    )
    version_match: bool | None = (
        executed_version == best_version if (executed_version and best_version) else None
    )

    return {
        "executedIsTopRanked": executed_is_top_ranked,
        "executedIsBestScoredAsset": executed_is_best_scored_asset,
        "executedRank": rank if isinstance(rank, int) else None,
        "bestScoredAssetId": best_text or None,
        # La identidad se publica TAL CUAL la declara la foto (o ``None`` si no la declara): no
        # se deduce del ticker ni del rank. Las fotos anteriores a la 057 viajan como hueco.
        "bestScoredPresetKey": best_preset or None,
        "bestScoredStrategyVersion": best_version or None,
        "executedPresetKey": executed_preset or None,
        "executedStrategyVersion": executed_version or None,
        "presetMatch": preset_match,
        "versionMatch": version_match,
        "measurement": (
            MEASUREMENT_COMPLETE
            if (executed_is_top_ranked is not None or executed_is_best_scored_asset is not None)
            else MEASUREMENT_UNKNOWN
        ),
        # Medición de la IDENTIDAD, separada del veredicto rank/activo: un hueco de identidad no
        # degrada una comparación de puesto que sí se pudo hacer, pero tampoco se disfraza.
        # Tri-estado: ``COMPLETE`` solo con preset Y versión contrastados; ``PARTIAL`` con uno;
        # ``UNKNOWN`` con ninguno. Declarar ``COMPLETE`` con medio término afirmaría una
        # identidad completa que no se midió.
        "strategyMeasurement": _identity_measurement(
            preset_measured=preset_match is not None,
            version_measured=version_match is not None,
        ),
    }


def value_strategy(cycles: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Identidad EJECUTADA que declara el VALOR, con los resolutores canónicos reutilizados.

    Reutiliza ``estudio_audit._cycles_for_symbol`` (clave canónica ``cycleId``, orden NATURAL y
    deduplicación declarada) y ``estudio_audit._strategy_for_symbol`` (identidad única o
    **AMBIGUA**) — el MISMO resolutor con el que se atribuye el dinero por valor, para que la
    evidencia no derive una segunda verdad. Un valor cuyos ciclos declaran identidades distintas
    NO elige «ganadora»: ``presetKey``/``version`` viajan ``None`` con su bandera de ambigüedad.
    """
    rows, unlinked, duplicates = _cycles_for_symbol(list(cycles))
    return {
        "cycles": rows,
        "unlinkedCycles": unlinked,
        "duplicateCycles": duplicates,
        **_strategy_for_symbol(rows),
    }


def value_strategy_from_dia_d(verifications: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Identidad que declaran las verificaciones DÍA-D del valor (fuente durable INDEPENDIENTE).

    Mismo resolutor canónico (identidad única o ambigua) sobre OTRA fuente durable: sirve de
    contraste independiente de la identidad sellada por los ciclos.
    """
    rows: list[dict[str, Any]] = []
    for verification in verifications:
        if not isinstance(verification, Mapping):
            continue
        rows.append(
            {
                "strategyPresetKey": verification.get("strategyPresetKey"),
                "strategyVersion": verification.get("strategyVersion"),
            }
        )
    return {"verifications": len(rows), **_strategy_for_symbol(rows)}


def executed_vs_dia_d(
    *,
    executed: Mapping[str, Any] | None,
    verification: Mapping[str, Any] | None,
) -> dict[str, Any]:
    """Coincidencia de identidad entre el ciclo EJECUTADO y su verificación DÍA-D.

    Dos fuentes durables **INDEPENDIENTES**: el hecho de decisión del ciclo
    (``strategyPresetKey``) y la fila ``dia_d_cycle_verifications``. Con la misma clave EXACTA la
    coincidencia es ``True``; con claves distintas es ``False``; sin alguna de las dos no se puede
    afirmar (``None``). Nunca se fabrica un ``False`` a partir de una sola parte.
    """
    executed_map = executed if isinstance(executed, Mapping) else {}
    cycle_preset = executed_map.get("strategyPresetKey")
    cycle_text = str(cycle_preset).strip() if cycle_preset is not None else ""
    dia_d_preset = (
        verification.get("strategyPresetKey") if isinstance(verification, Mapping) else None
    )
    dia_d_text = str(dia_d_preset).strip() if dia_d_preset is not None else ""
    if cycle_text and dia_d_text:
        matches: bool | None = cycle_text == dia_d_text
    else:
        matches = None
    return {
        "matches": matches,
        "cyclePresetKey": cycle_text or None,
        "diaDPresetKey": dia_d_text or None,
        "measurement": MEASUREMENT_COMPLETE if matches is not None else MEASUREMENT_UNKNOWN,
    }


def dia_d_link(
    *,
    cycle: Mapping[str, Any] | None,
    verification: Mapping[str, Any] | None,
) -> dict[str, Any]:
    """Declara si el ciclo puede ENLAZAR una verificación DÍA-D, reutilizando el builder puro.

    Reutiliza ``build_dia_d_cycle_verification_draft`` (el MISMO helper con el que la app escribe
    el borrador de ``upsert``, sin duplicar sus precondiciones): compone el borrador con los
    hechos durables disponibles y publica ``linkable``. Un borrador incompleto NO se fabrica —
    viaja ``None`` con ``linkable=False`` (``UNKNOWN ≠ 0``) y el ciclo declara el hueco.
    """
    cycle_map = cycle if isinstance(cycle, Mapping) else {}
    verification_map = verification if isinstance(verification, Mapping) else {}
    payload: dict[str, Any] = {
        "cycleId": cycle_map.get("cycleId"),
        "instrumentId": cycle_map.get("instrumentId"),
        "symbol": verification_map.get("symbol"),
        "diaD": verification_map.get("diaD"),
        "endDate": verification_map.get("endDate"),
        "mode": verification_map.get("mode"),
        "strategyPresetKey": verification_map.get("strategyPresetKey")
        or cycle_map.get("strategyPresetKey"),
        "strategyVersion": verification_map.get("strategyVersion")
        or cycle_map.get("strategyVersion"),
        "band": verification_map.get("band"),
        "result": verification_map.get("result"),
    }
    draft = build_dia_d_cycle_verification_draft(payload)
    return {
        "linkable": draft is not None,
        "draft": draft,
        "measurement": MEASUREMENT_COMPLETE if draft is not None else MEASUREMENT_UNKNOWN,
    }


def _decimal_or_none(value: Any) -> Any:
    """``Decimal`` del valor si es cuantificable; ``None`` si no (nunca ``0`` de relleno)."""
    if value is None or isinstance(value, bool):
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


def pnl_reconciliation(cycle: Mapping[str, Any] | None) -> dict[str, Any]:
    """Consistencia de publicación del P&L: ``CYCLE_CLOSED`` vs ``SETTLEMENT``.

    El ``CYCLE_CLOSED`` lo reconstruye ``cycles_from_fills`` y el ``SETTLEMENT`` lo declara el
    hecho durable; deben cuadrar al **quantum del dinero** (``NUMERIC(18,6)``). Sin ambas
    cifras la conciliación es un hueco (``None``), nunca un ``True`` optimista.

    LÍMITE DECLARADO (ADR-051): las dos cifras son derivados de la MISMA autoridad (el FIFO de
    fills), así que esto mide que la publicación no divergió — **no** es una conciliación
    independiente contra el libro aplicado. Un gate que solo se compara consigo mismo no mide
    nada más que eso, y así se declara en vez de aparentar una garantía que no existe.

    Con ``pnlPolicy`` en el hecho se publica además con qué aritmética se midió cada lado.
    Un settlement de la política HISTÓRICA (o sin política declarada) no se compara con el
    ciclo vigente: se declara ``reconciled = None`` con ``settlement_policy_stale``. Compararlos
    obligaría a tolerar justo el hueco que el contrato eliminó.
    """
    index = _steps_index(cycle)
    closed_step = index.get("CYCLE_CLOSED")
    settlement_step = index.get("SETTLEMENT")
    closed_pnl = _decimal_or_none(_fact_value(closed_step, "pnl"))
    exact_pnl = _decimal_or_none(_fact_value(closed_step, "pnlExact"))
    closed_policy = _fact_value(closed_step, "pnlPolicy")
    settlement_pnl = _decimal_or_none(_fact_value(settlement_step, "pnl"))
    settlement_policy = _fact_value(settlement_step, "pnlPolicy")
    notes: list[str] = []
    if isinstance(cycle, Mapping):
        declared_notes = cycle.get("notes")
        if isinstance(declared_notes, Sequence) and not isinstance(declared_notes, (str, bytes)):
            notes = [str(note) for note in declared_notes if note]
    superseded = "settlement_policy_superseded" in notes
    stale = settlement_pnl is not None and not is_current_policy(settlement_policy)
    if closed_pnl is None or settlement_pnl is None:
        reconciled: bool | None = None
    elif stale:
        # El hecho existe pero su aritmética no es la del ciclo: no se tolera la diferencia.
        reconciled = None
        if "settlement_policy_stale" not in notes:
            notes.append("settlement_policy_stale")
    else:
        reconciled = closed_pnl.quantize(_MONEY, rounding=ROUND_HALF_UP) == settlement_pnl.quantize(
            _MONEY, rounding=ROUND_HALF_UP
        )
    return {
        "cycleClosedPnl": None if closed_pnl is None else str(closed_pnl),
        # ADR-051 — la magnitud de ATRIBUCIÓN (FIFO exacto) del mismo ciclo. Es contra ella
        # contra la que se mide el residuo de cuantización, no contra el dinero publicado.
        "cycleExactPnl": None if exact_pnl is None else str(exact_pnl),
        "settlementPnl": None if settlement_pnl is None else str(settlement_pnl),
        "policy": None if closed_policy is None else str(closed_policy),
        "settlementPolicy": None if settlement_policy is None else str(settlement_policy),
        "superseded": superseded,
        "reconciled": reconciled,
        "measurement": MEASUREMENT_COMPLETE if reconciled is not None else MEASUREMENT_UNKNOWN,
        "notes": notes,
    }


def _iso_instant(moment: Any) -> str | None:
    """ISO-UTC (``...Z``) de un instante; ``None`` si no se puede afirmar."""
    parsed = _parse_instant(moment)
    return None if parsed is None else parsed.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _day_of(instant: Any) -> str | None:
    """Día ``YYYY-MM-DD`` de una marca temporal durable; ``None`` si no se puede afirmar."""
    text = str(instant or "").strip()
    if len(text) < 10:
        return None
    day = text[:10]
    try:
        _ = datetime.strptime(day, "%Y-%m-%d")
    except ValueError:
        return None
    return day


def _cycle_day(cycle: Mapping[str, Any] | None, step_id: str) -> str | None:
    """Día del hecho durable de ``step_id`` (``at``); ``None`` si la etapa no lo declara."""
    step = _steps_index(cycle).get(step_id)
    return _day_of(step.get("at")) if isinstance(step, Mapping) else None


def _cycle_anchor_instant(cycle: Mapping[str, Any] | None) -> str | None:
    """Instante con el que se ancla la foto TOP3 del ciclo: el de la SEÑAL, o el de la reserva.

    Es el momento en que la decisión se tomó. Sin él no se puede afirmar qué foto estaba
    vigente y la comparación con la mejor puntuada queda como hueco declarado.
    """
    index = _steps_index(cycle)
    for step_id in ("SIGNAL", "RESERVATION"):
        step = index.get(step_id)
        at = step.get("at") if isinstance(step, Mapping) else None
        text = str(at).strip() if at is not None else ""
        if text:
            return text
    return None


def _cycle_view(
    cycle: Mapping[str, Any],
    *,
    best_scored: Mapping[str, Any] | None,
    best_scored_anchor: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Fila de evidencia de UN ciclo: identidad + cadena + ejecutada vs mejor puntuada.

    ``best_scored`` es la fila rank 1 de la foto VIGENTE EN EL INSTANTE DEL CICLO (no la última
    del día): comparar contra una foto posterior a la entrada mezclaba dos momentos.
    ``best_scored_anchor`` declara contra qué foto se comparó (o por qué no hay ninguna).
    """
    steps = project_cycle_steps(cycle)
    executed = executed_identity(cycle)
    executed_with_instrument = {
        **executed,
        "instrumentId": cycle.get("instrumentId"),
        "cycleId": cycle.get("cycleId"),
        "opportunityId": cycle.get("opportunityId"),
        "direction": cycle.get("direction"),
    }
    compare = resolve_executed_vs_best(
        executed=executed_with_instrument, best_scored=best_scored
    )
    if best_scored_anchor is not None:
        compare = {**compare, "anchor": dict(best_scored_anchor)}
    return {
        "cycleId": cycle.get("cycleId"),
        "instrumentId": cycle.get("instrumentId"),
        "direction": cycle.get("direction"),
        "closed": cycle.get("closed"),
        "opportunityId": cycle.get("opportunityId"),
        # Gap 2 — la atribución señal → plan que sella el ciclo (``None`` = no consta).
        "signalId": cycle.get("signalId"),
        "planId": cycle.get("planId"),
        # Handoff ESTUDIO → AUTO (058): propuesta adoptada y estado de atribución por
        # igualdad de identidades durables (``exact``/``mismatch``/``not_proposed``/…).
        "dailyProposal": cycle.get("dailyProposal"),
        "attribution": cycle.get("attribution"),
        # Día de ENTRADA durable (``at`` de la reserva) y de cierre (``closedAt`` del
        # resultado). Son hechos: sin ellos la UI no inventa la fecha del DÍA-D del valor.
        "entryDay": _cycle_day(cycle, "RESERVATION"),
        "exitDay": _day_of(
            (cycle.get("result") or {}).get("closedAt")
            if isinstance(cycle.get("result"), Mapping)
            else None
        ),
        "executed": executed,
        "bestScored": dict(best_scored) if isinstance(best_scored, Mapping) else None,
        "executedVsBest": compare,
        "steps": steps,
        "chain": chain_gaps(cycle),
        "pnl": pnl_reconciliation(cycle),
        "diaD": cycle.get("diaD"),
        "executedVsDiaD": executed_vs_dia_d(executed=executed, verification=cycle.get("diaD")),
        "diaDLink": dia_d_link(cycle=cycle, verification=cycle.get("diaD")),
        "result": cycle.get("result"),
        "notes": list(cycle.get("notes") or []),
    }


def build_chain_evidence_artifact(
    *,
    account_id: str,
    estudio: Mapping[str, Any] | None,
    cycles: Sequence[Mapping[str, Any]],
    best_scored: Mapping[str, Any] | None = None,
    best_scored_by_cycle: Mapping[str, Mapping[str, Any]] | None = None,
    as_of: str | None = None,
    meta: Mapping[str, Any] | None = None,
    limits: Sequence[str] | None = None,
    read_gaps: Mapping[str, str | None] | None = None,
) -> dict[str, Any]:
    """Artefacto canónico de la evidencia de cadena por valor de ESTUDIO (puro y determinista).

    Agrupa los ciclos por valor de ESTUDIO y, por ciclo, publica la cadena de 9 etapas, la
    identidad EJECUTADA y el veredicto contra la mejor puntuada. No rellena ceros: un valor sin
    ciclos declara ``cycles=[]`` y ``complete=False`` con su hueco.

    ``best_scored_by_cycle`` (``cycleId -> {"bestScored", "anchor"}``) es la foto ANCLADA al
    instante de cada ciclo. Sin anclaje para un ciclo se cae a ``best_scored`` (la última foto),
    que es el comportamiento histórico: la ruta lo puebla siempre que puede fechar el ciclo.

    ``read_gaps`` (C-1, auditoría 2.88.179) declara qué etapas NO se pudieron LEER: una etapa
    cuyo motivo sea distinto de ``None`` no está medida, y su ausencia de datos no es una
    afirmación de ausencia real. Sin publicarlo, el artefacto decía lo mismo con ``[]`` que con
    «la lectura falló».
    """
    estudio_ids: list[str] = []
    if isinstance(estudio, Mapping):
        raw_ids = estudio.get("instrumentIds")
        if isinstance(raw_ids, Sequence) and not isinstance(raw_ids, (str, bytes)):
            estudio_ids = [str(i) for i in raw_ids if i]

    anchored = best_scored_by_cycle or {}

    def _view(cycle: Mapping[str, Any]) -> dict[str, Any]:
        entry = anchored.get(str(cycle.get("cycleId") or ""))
        if isinstance(entry, Mapping):
            return _cycle_view(
                cycle,
                best_scored=entry.get("bestScored"),
                best_scored_anchor=entry.get("anchor"),
            )
        return _cycle_view(cycle, best_scored=best_scored)

    by_instrument: dict[str, list[Mapping[str, Any]]] = {}
    for cycle in cycles:
        if not isinstance(cycle, Mapping):
            continue
        key = str(cycle.get("instrumentId") or "").strip()
        by_instrument.setdefault(key, []).append(cycle)

    values: list[dict[str, Any]] = []
    for instrument_id in estudio_ids:
        raw_cycles = by_instrument.get(instrument_id, [])
        cycle_views = [_view(cycle) for cycle in raw_cycles]
        complete = bool(cycle_views) and all(view["chain"]["complete"] for view in cycle_views)
        values.append(
            {
                "instrumentId": instrument_id,
                "cycles": cycle_views,
                "measured": bool(cycle_views),
                "complete": complete,
                "unmeasured": [] if cycle_views else ["no_cycles_for_value"],
                # Identidad EJECUTADA que declara el VALOR (resolutor canónico reutilizado sobre
                # los hechos durables de sus ciclos) y contraste INDEPENDIENTE con lo que sellan
                # sus verificaciones DÍA-D.
                "strategy": value_strategy(raw_cycles),
                "strategyDiaD": value_strategy_from_dia_d(
                    [view["diaD"] for view in cycle_views if isinstance(view.get("diaD"), Mapping)]
                ),
            }
        )

    # Ciclos cuyo instrumento NO está en ESTUDIO (universo declarado): no se descartan en
    # silencio; se declaran aparte como ciclos fuera del universo.
    estudio_set = set(estudio_ids)
    outside = [
        _view(cycle)
        for instrument_id, raw in by_instrument.items()
        if instrument_id not in estudio_set
        for cycle in raw
    ]

    measured = sum(1 for value in values if value["measured"])
    complete_values = sum(1 for value in values if value["complete"])
    all_cycles = [view for value in values for view in value["cycles"]] + outside
    best_scored_block: dict[str, Any] | None = None
    if isinstance(best_scored, Mapping):
        # V2.88.153 — la foto cross-asset YA sella la identidad del candidato ganador desde la
        # migración 057. Se publica lo que la fila declare; el hueco (``None``) solo significa
        # «la foto no lo declara» (fotos históricas), nunca una identidad inferida.
        best_preset = str(best_scored.get("strategyPresetKey") or "").strip()
        best_version = str(best_scored.get("strategyVersion") or "").strip()
        best_scored_block = {
            **dict(best_scored),
            "bestScoredPresetKey": best_preset or None,
            "bestScoredStrategyVersion": best_version or None,
            # La foto se mide por lo que DECLARA: ``COMPLETE`` exige preset y versión;
            # ``PARTIAL`` una sola; ``UNKNOWN`` ninguna (históricas pre-057). Es la misma
            # regla que ``resolve_executed_vs_best``, no una segunda verdad.
            "strategyMeasurement": _identity_measurement(
                preset_measured=bool(best_preset),
                version_measured=bool(best_version),
            ),
        }

    # O-1 (auditoría 2.88.179) — el enlace durable sella la propuesta como CONSUMIDA al
    # APROBAR el plan, antes de emitir la orden. Demuestra señal→plan→decisión del ciclo,
    # no que la orden saliera ni que hubiera fill: se rotula para que nadie lea «exact»
    # como una afirmación de ejecución.
    declared_limits = [str(item) for item in (limits or ())]
    if any(
        isinstance(cycle.get("attribution"), Mapping)
        and cycle["attribution"].get("source") == "durable_link"
        for cycle in all_cycles
    ):
        declared_limits.append(
            "La atribución durable enlaza la propuesta CONSUMIDA al aprobar el plan (antes de "
            "emitir la orden): demuestra la señal→plan→decisión del ciclo, no que la orden se "
            "emitiera ni que hubiera fill."
        )
    return {
        "kind": "AUTO_ESTUDIO_CHAIN_EVIDENCE",
        "readOnly": True,
        "schemaVersion": "auto-estudio-chain-v1",
        "accountId": account_id,
        "asOf": as_of or datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "estudio": {
            "status": (estudio or {}).get("status") if isinstance(estudio, Mapping) else None,
            "values": len(estudio_ids),
        },
        "summary": {
            "values": len(estudio_ids),
            "measured": measured,
            "complete": complete_values,
            "cycles": len(all_cycles),
            "cyclesComplete": sum(1 for view in all_cycles if view["chain"]["complete"]),
            "bestScoredPresent": best_scored is not None,
        },
        "bestScored": best_scored_block,
        "values": values,
        "cyclesOutsideEstudio": outside,
        "meta": {str(k): v for k, v in (meta or {}).items()},
        "limits": declared_limits,
        # C-1 — huecos de LECTURA por etapa (``None`` = la etapa se midió). Viaja en el
        # artefacto para que un ``[]`` legítimo no se confunda con una lectura fallida.
        "readGaps": {str(k): v for k, v in (read_gaps or {}).items()},
    }


def _parse_instant(raw: Any) -> datetime | None:
    """Instante tz-aware de una marca ISO (o ``None`` si no se puede afirmar)."""
    if isinstance(raw, datetime):
        return raw if raw.tzinfo is not None else raw.replace(tzinfo=UTC)
    text = str(raw or "").strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=UTC)


def _run_bar_instant(run_id: str, account_id: str) -> datetime | None:
    """Instante de la barra que sella el ``run_id`` (``top3-<cuenta>-<barra ISO>``), o ``None``.

    El productor ancla el ``run_id`` al inicio de la barra de decisión, así que el sufijo ES la
    marca temporal de la foto. Si el id no declara una fecha legible, la foto no sirve de ancla
    temporal y se declara como tal (``bar = None``).
    """
    prefix = f"top3-{account_id}-"
    if not run_id.startswith(prefix):
        return None
    return _parse_instant(run_id[len(prefix) :])


def _clean_identity_text(value: Any) -> str | None:
    """Identidad declarada: texto sin blancos, o ``None`` (N-155-3: ``""`` no es identidad)."""
    text = str(value).strip() if value is not None else ""
    return text or None


def _top3_row(row: Any, *, run_id: str) -> dict[str, Any]:
    """Fila pública de una foto TOP3 (contrato estable + ``runId`` de su foto)."""
    _run, rank, asset_id, combined, components, regime, preset, version = row
    return {
        "assetId": asset_id,
        "rank": rank,
        "combined": combined,
        "components": dict(components or {}) if isinstance(components, Mapping) else components,
        "regime": regime,
        "strategyPresetKey": _clean_identity_text(preset),
        "strategyVersion": _clean_identity_text(version),
        # Foto de la que sale la fila: la UI puede decir CONTRA QUÉ foto se comparó.
        "runId": run_id,
    }


async def read_top3_snapshots(
    session: Any,
    account_id: str,
    *,
    raise_on_error: bool = False,
) -> list[dict[str, Any]]:
    """Lee (read-only) TODAS las fotos durables del selector cross-asset, la más nueva primero.

    Cada elemento es ``{"runId", "bar", "rows": [...]}`` donde ``bar`` es el instante de la
    barra de decisión parseado del ``run_id`` (``top3-<cuenta>-<barra ISO>``) y ``rows`` las
    filas de esa foto. Devuelve ``[]`` si no hay ninguna foto o si la lectura falla (el hueco se
    declara aguas arriba; nunca una foto inventada).

    Leer todas las fotos (y no solo la última) es lo que permite contrastar un ciclo con la
    foto VIGENTE EN SU INSTANTE: comparar un ciclo antiguo con la última foto del día mezclaba
    dos momentos y podía reportar una divergencia de estrategia que solo era de tiempo.

    ``raise_on_error`` distingue «no hay fotos» de «la lectura falló»: el parte diario necesita
    declarar el segundo como medición caída (``selector_identity_unavailable``) y no como «no
    hay ganador». El default mantiene el comportamiento histórico (``[]``).
    """
    from sqlalchemy import select

    from bolsa_infrastructure.database.models.tables import Top3OpportunityRow

    try:
        rows = (
            await session.execute(
                select(
                    Top3OpportunityRow.run_id,
                    Top3OpportunityRow.rank,
                    Top3OpportunityRow.asset_id,
                    Top3OpportunityRow.combined,
                    Top3OpportunityRow.components,
                    Top3OpportunityRow.regime,
                    Top3OpportunityRow.strategy_preset_key,
                    Top3OpportunityRow.strategy_version,
                )
                .where(Top3OpportunityRow.run_id.like(f"top3-{account_id}-%"))
                .order_by(Top3OpportunityRow.run_id.desc(), Top3OpportunityRow.rank.asc())
            )
        ).all()
    except Exception:  # noqa: BLE001 — sin foto el hueco se declara, nunca se finge.
        if raise_on_error:
            raise
        return []
    if not rows:
        return []

    grouped: dict[str, list[Any]] = {}
    for row in rows:
        grouped.setdefault(str(row[0]), []).append(row)

    snapshots: list[dict[str, Any]] = []
    for run_id, run_rows in grouped.items():
        snapshots.append(
            {
                "runId": run_id,
                "bar": _run_bar_instant(run_id, account_id),
                "rows": [_top3_row(row, run_id=run_id) for row in run_rows],
            }
        )
    # Más nueva primero. Una foto cuyo ``run_id`` no se puede fechar va AL FINAL: no se puede
    # afirmar que sea anterior a nada, así que no sirve de ancla temporal.
    snapshots.sort(
        key=lambda snap: (
            snap["bar"] is not None,
            snap["bar"] or datetime.min.replace(tzinfo=UTC),
            snap["runId"],
        ),
        reverse=True,
    )
    return snapshots


def snapshot_as_of(
    snapshots: Sequence[Mapping[str, Any]] | None,
    at: Any,
) -> dict[str, Any] | None:
    """(PURA) foto durable vigente en ``at``: la más reciente con ``bar <= at``, o ``None``.

    ``None`` significa «no había ninguna foto publicada en ese instante» — un hueco declarado,
    no una foto vacía. Sin instante de referencia tampoco se elige foto: no se puede afirmar
    que la comparación sea contemporánea.
    """
    moment = _parse_instant(at)
    if moment is None or not snapshots:
        return None
    for snap in snapshots:
        if not isinstance(snap, Mapping):
            continue
        bar = snap.get("bar")
        if isinstance(bar, datetime) and bar <= moment:
            return dict(snap)
    return None


def snapshot_for_day(
    snapshots: Sequence[Mapping[str, Any]] | None,
    day: Any,
) -> dict[str, Any] | None:
    """(PURA) foto durable del selector PUBLICADA en el día ``day``, o ``None``.

    Gap 1 — el parte diario se contrasta con la foto del MISMO día (no con la última
    disponible): una foto de otro día no es evidencia de lo que el selector eligió hoy.
    Se devuelve la más reciente cuya barra caiga en ese día. ``None`` = no hay foto de ese día
    (hueco declarado), nunca una foto de otro día disfrazada.
    """
    target = _day_of(day) if not isinstance(day, datetime) else _day_of(_iso_instant(day))
    if not target or not snapshots:
        return None
    for snap in snapshots:
        if not isinstance(snap, Mapping):
            continue
        bar = snap.get("bar")
        bar_day = _day_of(_iso_instant(bar)) if isinstance(bar, datetime) else None
        if bar_day == target:
            return dict(snap)
    return None


def selector_winner(snapshot: Mapping[str, Any] | None) -> dict[str, Any] | None:
    """(PURA) ganador del selector (fila ``rank == 1``) con su identidad y su foto.

    Publica TAL CUAL lo que declara la foto durable: activo, preset, versión y la foto de la
    que sale (``runId``/``bar``). Sin fila rank 1 devuelve ``None`` (hueco declarado): no se
    inventa un ganador ni se asume el primero de la lista.
    """
    row = best_scored_asset(snapshot)
    if row is None:
        return None
    snap = snapshot if isinstance(snapshot, Mapping) else {}
    return {
        "assetId": _clean_identity_text(row.get("assetId")),
        "rank": _positive_int(row.get("rank")),
        "combined": row.get("combined"),
        "regime": row.get("regime"),
        "presetKey": _clean_identity_text(row.get("strategyPresetKey")),
        "strategyVersion": _clean_identity_text(row.get("strategyVersion")),
        "runId": snap.get("runId"),
        "bar": _iso_instant(snap.get("bar")),
    }


async def read_top3_snapshot(
    session: Any,
    account_id: str,
) -> dict[str, Any] | None:
    """Lee (read-only) la foto durable MÁS RECIENTE del selector cross-asset del motor.

    Devolve ``{"runId", "rows":[{assetId, rank, combined, components, regime,
    strategyPresetKey, strategyVersion, runId}]}`` o ``None`` si no hay ninguna foto (hueco
    declarado, nunca una lista vacía disfrazada de medición). ``strategyPresetKey``/
    ``strategyVersion`` (V2.88.153) viajan desde la fila; ``None`` cuando la foto no los declara
    (históricas) o cuando la columna trae solo blancos (N-155-3: ``""`` no es una identidad).
    """
    snapshots = await read_top3_snapshots(session, account_id)
    if not snapshots:
        return None
    newest = snapshots[0]
    return {"runId": newest["runId"], "rows": [dict(row) for row in newest["rows"]]}


async def read_dia_d_verifications(
    session: Any,
    account_id: str,
    *,
    cycle_ids: Sequence[str] | None = None,
) -> DiaDVerificationsRead:
    """Lee (read-only) las verificaciones DÍA-D enlazadas a ciclos, indexadas por ``cycleId``.

    Cierra el último eslabón de la cadena (``verificación DÍA D``). Sin verificación para un
    ciclo, ese ciclo simplemente **no aparece** en el mapa: la ausencia se declara (``diaD=None``
    en la evidencia), nunca se finge.

    **C-1 (auditoría 2.88.179).** Un fallo de lectura NO es «no hay verificación»: se devuelve
    ``read=False`` con su motivo y el artefacto lo declara. La consulta va dentro de un
    SAVEPOINT (``begin_nested``) para que un statement fallido no deje abortada la transacción
    de la sesión compartida del tick: sin él, esa sola caída vaciaba también los eslabones
    siguientes que leen de la misma sesión.
    """
    from sqlalchemy import select

    from bolsa_infrastructure.database.models.tables import DiaDCycleVerificationRow

    stmt = select(
        DiaDCycleVerificationRow.cycle_id,
        DiaDCycleVerificationRow.dia_d,
        DiaDCycleVerificationRow.end_date,
        DiaDCycleVerificationRow.mode,
        DiaDCycleVerificationRow.band,
        DiaDCycleVerificationRow.strategy_preset_key,
        DiaDCycleVerificationRow.strategy_version,
        DiaDCycleVerificationRow.result,
        DiaDCycleVerificationRow.instrument_id,
        DiaDCycleVerificationRow.symbol,
        DiaDCycleVerificationRow.created_at,
    ).where(DiaDCycleVerificationRow.account_id == account_id)
    if cycle_ids:
        stmt = stmt.where(DiaDCycleVerificationRow.cycle_id.in_(list(cycle_ids)))
    try:
        async with session.begin_nested():
            rows = (
                await session.execute(
                    stmt.order_by(DiaDCycleVerificationRow.created_at.asc())
                )
            ).all()
    except Exception:  # noqa: BLE001 — sin lectura el eslabón se declara NO MEDIDO.
        logger.warning(
            "verificaciones DÍA-D ilegibles — reason=%s account=%s",
            DIA_D_UNREADABLE,
            account_id,
            exc_info=True,
        )
        return DiaDVerificationsRead(by_cycle={}, read=False, reason=DIA_D_UNREADABLE)
    out: dict[str, dict[str, Any]] = {}
    for (
        cycle_id,
        dia_d,
        end_date,
        mode,
        band,
        preset,
        version,
        result,
        instrument_id,
        symbol,
        _created,
    ) in rows:
        key = str(cycle_id).strip() if cycle_id is not None else ""
        if not key:
            continue
        # La ÚLTIMA verificación del ciclo manda (se sobrescribe en orden ascendente de fecha).
        out[key] = {
            "diaD": dia_d,
            "endDate": end_date,
            "mode": mode,
            "band": band,
            "strategyPresetKey": preset,
            "strategyVersion": version,
            "instrumentId": instrument_id,
            "symbol": symbol,
            "result": dict(result) if isinstance(result, Mapping) else result,
        }
    return DiaDVerificationsRead(by_cycle=out, read=True)


def canonical_instrument_identity(
    raw_instrument_id: Any,
    catalog_row: Sequence[Any] | None,
) -> tuple[str | None, str | None]:
    """Canoniza la identidad del instrumento a la del **catálogo** (``(id, symbol)``).

    El motor identifica el instrumento por su ``id``, pero los entornos de **siembra/legacy**
    (p. ej. el seed del harness E2E) pueden usar el propio **SÍMBOLO** como ``instrument_id``.
    Cuando el catálogo conoce el instrumento —por ``id`` **o** por ``symbol``— la identidad
    persistida se canoniza a su **id de catálogo**: la MISMA que usa el resto del producto
    (``/instruments/<id>/…``) y la que el navegador declara como contraste en el DTO DÍA-D.

    Sin fila de catálogo se conserva el valor **CRUDO** y el símbolo es un **hueco declarado**:
    nunca se inventa una identidad (doctrina ``UNKNOWN ≠ 0``).

    Falsable: ``canonical_instrument_identity("ACS", ("uuid-1", "ACS")) == ("uuid-1", "ACS")``;
    ``canonical_instrument_identity("ACS", None) == ("ACS", None)``.
    """
    raw = str(raw_instrument_id or "").strip() or None
    if catalog_row is None:
        return raw, None
    catalog_id = str(catalog_row[0] or "").strip() or None
    raw_symbol = catalog_row[1]
    symbol = str(raw_symbol).strip() if raw_symbol else None
    return catalog_id or raw, symbol


async def resolve_dia_d_cycle_facts(
    session: Any,
    account_id: str,
    *,
    cycle_id: str,
) -> DiaDCycleFacts | None:
    """Identidad DURABLE del ciclo AUTO para anclar la verificación DÍA-D (``None`` si no existe).

    Resuelve, ACOTADO POR CUENTA, el instrumento (de la reserva de entrada del ciclo), su
    símbolo (del catálogo) y la identidad EXACTA de la estrategia ejecutada que sella el ciclo
    (``strategyPresetKey``/``strategyVersion``, leída del hecho durable, NUNCA del navegador).
    La identidad del instrumento se **canoniza** al id del catálogo cuando el catálogo lo conoce
    (siembra/legacy pueden usar el símbolo como id); sin fila se conserva el valor crudo.
    Un ``cycleId`` sin reserva durable en esa cuenta ⇒ ``None`` (el llamante declara ``404``).
    """
    import sqlalchemy as sa

    from bolsa_application.reservation_store import PostgresReservationStore
    from bolsa_infrastructure.database.models.tables import InstrumentRow

    key = str(cycle_id or "").strip()
    if not key or not account_id:
        return None
    reservations = await PostgresReservationStore(
        session, autocommit=False
    ).list_by_cycle_ids(account_id, [key], limit=1)
    if not reservations:
        return None

    raw_instrument_id = str(reservations[0].instrument_id or "").strip() or None
    catalog_row: Sequence[Any] | None = None
    if raw_instrument_id:
        try:
            # El motor identifica el instrumento por su id, pero los entornos de siembra/legacy
            # pueden usar el propio símbolo como id: se aceptan las DOS costuras y, con fila de
            # catálogo, la identidad se canoniza a su id (nunca se inventa: sin fila se conserva
            # el valor crudo y el símbolo es un hueco declarado).
            catalog_row = (
                await session.execute(
                    sa.select(InstrumentRow.id, InstrumentRow.symbol)
                    .where(
                        sa.or_(
                            InstrumentRow.id == raw_instrument_id,
                            InstrumentRow.symbol == raw_instrument_id,
                        )
                    )
                    .limit(1)
                )
            ).first()
        except Exception:  # noqa: BLE001 — catálogo ilegible: crudo + huecos declarados.
            catalog_row = None
    instrument_id, symbol = canonical_instrument_identity(raw_instrument_id, catalog_row)

    monitor = await read_operational_monitor(session, account_id, cycle_id=key, limit=1)
    cycle = next(
        (
            row
            for row in (monitor.get("cycles") or [])
            if str(row.get("cycleId")) == key
        ),
        None,
    )
    cycle_map = cycle if isinstance(cycle, Mapping) else {}
    preset = cycle_map.get("strategyPresetKey")
    version = cycle_map.get("strategyVersion")
    return DiaDCycleFacts(
        cycle_id=key,
        instrument_id=instrument_id,
        symbol=symbol,
        strategy_preset_key=str(preset).strip() if preset is not None and str(preset).strip() else None,
        strategy_version=str(version).strip() if version is not None and str(version).strip() else None,
    )


async def read_daily_proposals(
    session: Any,
    account_id: str,
    *,
    cycle_ids: Sequence[str] | None = None,
    day: str | None = None,
) -> DailyProposalsRead:
    """Lee (read-only) las propuestas diarias ESTUDIO de la cuenta (``058``).

    Devuelve una fila por propuesta, en orden de creación (``rows``). ``consumedCycleId`` es el
    enlace DURABLE al ciclo que la adoptó; el resto son las identidades publicadas. Sin filas
    devuelve ``read=True`` y ``rows=()`` (el hueco se declara aguas arriba, nunca una propuesta
    inventada); si la lectura FALLA devuelve ``read=False`` con ``reason`` (C-1).

    **Por qué el resultado es tipado.** Antes un ``except`` devolvía ``[]`` con el comentario
    «el hueco se declara», pero no se declaraba nada: aguas abajo, ``links=[]`` producía
    ``not_proposed``/``no_daily_proposal`` —la afirmación contraria al hueco real—. Un fallo
    transitorio de BD, o un esquema sin ``058``, se leía como «este ciclo no nació de una
    propuesta del parte». Ahora el llamante SABE que no midió.

    La consulta va dentro de un SAVEPOINT (``begin_nested``): en PostgreSQL un statement
    fallido aborta la transacción de la sesión, así que las lecturas siguientes de la MISMA
    sesión (p. ej. la DÍA-D) fallaban también en silencio y un solo error vaciaba varios
    eslabones a la vez. El SAVEPOINT acota el daño a esta lectura.
    """
    from sqlalchemy import select

    from bolsa_infrastructure.database.models.tables import EstudioDailyProposalRow

    stmt = select(
        EstudioDailyProposalRow.id,
        EstudioDailyProposalRow.day,
        EstudioDailyProposalRow.instrument_id,
        EstudioDailyProposalRow.symbol,
        EstudioDailyProposalRow.decision_id,
        EstudioDailyProposalRow.signal_id,
        EstudioDailyProposalRow.bar_date,
        EstudioDailyProposalRow.status,
        EstudioDailyProposalRow.consumed_cycle_id,
        EstudioDailyProposalRow.consumed_at,
        EstudioDailyProposalRow.reason,
        EstudioDailyProposalRow.strategy_definition_id,
        EstudioDailyProposalRow.strategy_version,
        EstudioDailyProposalRow.preset_key,
        EstudioDailyProposalRow.created_at,
    ).where(EstudioDailyProposalRow.account_id == account_id)
    if cycle_ids:
        stmt = stmt.where(
            EstudioDailyProposalRow.consumed_cycle_id.in_(list(cycle_ids))
        )
    if day:
        stmt = stmt.where(EstudioDailyProposalRow.day == day)
    try:
        async with session.begin_nested():
            rows = (
                await session.execute(
                    stmt.order_by(EstudioDailyProposalRow.created_at.asc())
                )
            ).all()
    except Exception:  # noqa: BLE001 — esquema ausente/ilegible: el hueco se DECLARA.
        logger.warning(
            "propuestas diarias ilegibles — reason=%s account=%s",
            DAILY_PROPOSALS_UNREADABLE,
            account_id,
            exc_info=True,
        )
        return DailyProposalsRead(
            rows=(), read=False, reason=DAILY_PROPOSALS_UNREADABLE
        )
    out: list[dict[str, Any]] = []
    for row in rows:
        out.append(
            {
                "proposalId": row[0],
                "day": row[1],
                "instrumentId": row[2],
                "symbol": row[3],
                "planId": row[4],
                "signalId": row[5],
                "barDate": row[6],
                "status": row[7],
                "consumedCycleId": row[8],
                "consumedAt": _iso_instant(row[9]),
                "reason": row[10],
                "strategyDefinitionId": row[11],
                "strategyVersion": row[12],
                "presetKey": row[13],
                "createdAt": _iso_instant(row[14]),
            }
        )

    return DailyProposalsRead(rows=tuple(out), read=True)


def resolve_cycle_attribution(
    cycle: Mapping[str, Any],
    links: Sequence[Mapping[str, Any]],
    *,
    proposals_read: bool = True,
) -> dict[str, Any]:
    """Atribución del ciclo a su propuesta: por journal (preferente) o por enlace durable.

    Si el journal ya sella ``dailyProposal`` (el productor adoptó la propuesta), ese es el
    hecho y manda. Si no, pero la BD declara que una propuesta fue CONSUMIDA por este
    ``cycleId``, se compara contra ella —con el mismo criterio de IGUALDAD de ids— y se
    declara ``source: durable_link``. Varias propuestas reclamando el mismo ciclo es
    ``ambiguous`` (una contradicción declarada, nunca una elección arbitraria).

    **C-1 (auditoría 2.88.179).** ``proposals_read=False`` significa que la lectura de las
    propuestas FALLÓ. En ese caso ``links=[]`` no es evidencia de «no hubo propuesta»: se
    declara ``unmeasured``/``proposals_unreadable`` en vez de ``not_proposed``. El veredicto
    ya sellado por el journal (p. ej. ``exact``) NO se degrada: es un hecho durable.
    """
    current = cycle.get("attribution")
    if isinstance(current, Mapping) and current.get("state") != ADOPTION_ABSENT_NOT_PROPOSED:
        return dict(current)
    if len(links) > 1:
        return {
            "state": "ambiguous",
            "reason": "multiple_proposals_for_cycle",
            "measurement": MEASUREMENT_UNKNOWN,
            "proposalIds": [str(link.get("proposalId")) for link in links],
            "source": "durable_link",
        }
    if not links:
        if not proposals_read:
            # El hueco REAL es de lectura, no de propuesta: no se afirma lo contrario.
            return {
                "state": ADOPTION_ABSENT_UNMEASURED,
                "reason": DAILY_PROPOSALS_UNREADABLE,
                "measurement": MEASUREMENT_UNKNOWN,
            }
        return (
            dict(current)
            if isinstance(current, Mapping)
            else {
                "state": ADOPTION_ABSENT_NOT_PROPOSED,
                "reason": "no_daily_proposal",
                "measurement": MEASUREMENT_UNKNOWN,
            }
        )
    link = links[0]
    state = proposal_identity_matches(
        proposal_plan_id=link.get("planId"),
        proposal_signal_id=link.get("signalId"),
        cycle_plan_id=cycle.get("planId"),
        cycle_signal_id=cycle.get("signalId"),
    )
    return {
        "state": state,
        "reason": None
        if state == ADOPTION_EXACT
        else (
            "identity_mismatch"
            if state == ADOPTION_MISMATCH
            else ADOPTION_ABSENT_UNMEASURED
        ),
        "measurement": MEASUREMENT_COMPLETE
        if state in (ADOPTION_EXACT, ADOPTION_MISMATCH)
        else MEASUREMENT_UNKNOWN,
        "proposalPlanId": link.get("planId"),
        "proposalSignalId": link.get("signalId"),
        "proposalId": link.get("proposalId"),
        "proposalBarDate": link.get("barDate"),
        "source": "durable_link",
    }


async def read_estudio_chain_evidence(
    session: Any,
    account_id: str,
    *,
    engine_id: str = "auto-sim",
    limit: int = 100,
    cycle_id: str | None = None,
    instrument_id: str | None = None,
) -> dict[str, Any]:
    """Lee la cadena durable completa por ciclo y la foto del selector (para ejecutada vs mejor).

    Reutiliza ``read_operational_monitor`` como fuente ÚNICA de los hechos durables (no hay un
    segundo lector ni un segundo FIFO de P&L) y añade las fotos ``top3_opportunities`` para
    contrastar con la mejor puntuada. Anota, además, la verificación DÍA-D de cada ciclo (el
    último eslabón). ``session`` es una ``AsyncSession`` de SQLAlchemy.

    **Anclaje temporal (N-155-2).** Cada ciclo se compara con la foto VIGENTE EN SU INSTANTE
    (la más reciente con barra ``<=`` la señal/entrada), no con la última del día: comparar dos
    momentos distintos podía reportar una divergencia de estrategia que era solo de tiempo.
    ``bestScoredByCycle`` publica la foto usada (o el motivo del hueco). La foto global se
    conserva para la cabecera del artefacto.
    """
    monitor = await read_operational_monitor(
        session,
        account_id,
        engine_id=engine_id,
        limit=limit,
        cycle_id=cycle_id,
        instrument_id=instrument_id,
    )
    snapshots = await read_top3_snapshots(session, account_id)
    latest = snapshots[0] if snapshots else None
    snapshot = (
        None
        if cycle_id
        else ({"runId": latest["runId"], "rows": [dict(r) for r in latest["rows"]]} if latest else None)
    )

    raw_cycles = monitor.get("cycles") or []
    best_scored_by_cycle: dict[str, dict[str, Any]] = {}
    for cycle in raw_cycles:
        if not isinstance(cycle, Mapping):
            continue
        key = str(cycle.get("cycleId") or "")
        if not key:
            continue
        entry_at = _cycle_anchor_instant(cycle)
        anchored = snapshot_as_of(snapshots, entry_at)
        best_scored_by_cycle[key] = {
            "bestScored": best_scored_asset(anchored) if anchored is not None else None,
            "anchor": {
                "runId": anchored.get("runId") if anchored is not None else None,
                "bar": _iso_instant(anchored.get("bar")) if anchored is not None else None,
                "entryAt": entry_at,
                "measurement": (
                    MEASUREMENT_COMPLETE if anchored is not None else MEASUREMENT_UNKNOWN
                ),
                "reason": (
                    None
                    if anchored is not None
                    else (
                        "no_snapshot_at_or_before_entry"
                        if entry_at is not None
                        else "cycle_entry_at_not_durable"
                    )
                ),
            },
        }

    cycle_ids = [str(c.get("cycleId")) for c in raw_cycles if c.get("cycleId")]
    dia_d_read = await read_dia_d_verifications(
        session, account_id, cycle_ids=cycle_ids or None
    )
    dia_d_by_cycle = dia_d_read.by_cycle
    # Handoff ESTUDIO → AUTO (058): propuestas de la cuenta, indexadas por el ciclo que
    # las consumió. Es la prueba DURABLE de «señal del parte → plan → ciclo»; sin enlace
    # ni journal, el ciclo declara ``not_proposed`` (nunca se infiere por símbolo). Si la
    # LECTURA falla (C-1) el ciclo declara ``unmeasured``, no ``not_proposed``.
    proposals_read = await read_daily_proposals(
        session, account_id, cycle_ids=cycle_ids or None
    )
    proposals_by_cycle: dict[str, list[Mapping[str, Any]]] = {}
    for proposal in proposals_read.rows:
        consumed = str(proposal.get("consumedCycleId") or "").strip()
        if consumed:
            proposals_by_cycle.setdefault(consumed, []).append(proposal)
    cycles: list[dict[str, Any]] = []
    for cycle in raw_cycles:
        if not isinstance(cycle, Mapping):
            continue
        enriched = dict(cycle)
        enriched["diaD"] = dia_d_by_cycle.get(str(cycle.get("cycleId")))
        links = proposals_by_cycle.get(str(cycle.get("cycleId")), [])
        enriched["attribution"] = resolve_cycle_attribution(
            cycle, links, proposals_read=proposals_read.read
        )
        if enriched.get("dailyProposal") is None and links:
            link = links[0]
            enriched["dailyProposal"] = {
                "proposalId": link.get("proposalId"),
                "planId": link.get("planId"),
                "signalId": link.get("signalId"),
                "barDate": link.get("barDate"),
                "day": link.get("day"),
                "source": "durable_link",
            }
        cycles.append(enriched)
    return {
        "monitor": monitor,
        "cycles": cycles,
        "bestScored": best_scored_asset(snapshot),
        "bestScoredByCycle": best_scored_by_cycle,
        "top3": snapshot,
        "diaDByCycle": dia_d_by_cycle,
        "dailyProposals": list(proposals_read.rows),
        # C-1 — huecos de LECTURA declarados (``None`` = la etapa se midió). Antes viajaban
        # como listas/mapas vacíos indistinguibles de «no hay nada».
        "readGaps": {
            "dailyProposals": proposals_read.reason,
            "diaD": dia_d_read.reason,
        },
    }


async def day_durable_chain_counts(
    session: Any,
    account_id: str,
    day: str,
    *,
    instrument_ids: Sequence[str] | None = None,
) -> dict[str, int | None]:
    """Cuenta los hechos durables de la cadena para el día ``day`` (``[00:00, +24h)`` UTC).

    Devuelve un entero por etapa contable (``SIGNAL``/``TOP_N``/``RISK``/``ORDER``/``SETTLEMENT``)
    —compatible con el lado DECLARADO del artefacto DÍA-D, que también son cuentas— o ``None``
    si la lectura de la fuente falla (hueco declarado, nunca un ``0`` fabricado). Se usa para
    cerrar los huecos que ``v2_89`` declaraba en el lado EJECUTADO.

    ``instrument_ids`` acota TODAS las cuentas al watch del replay. Sin él el alcance es la
    cuenta completa (compatibilidad con el modo día completo).
    """
    from sqlalchemy import func, select

    from bolsa_infrastructure.database.models.tables import (
        DecisionJournalEntryRow,
        PortfolioReservationRow,
        Top3OpportunityRow,
    )

    scope_ids = sorted({str(item).strip() for item in (instrument_ids or []) if str(item).strip()})
    start = datetime.fromisoformat(f"{day}T00:00:00+00:00")
    end = start + timedelta(days=1)

    async def _count_event(event_type: str) -> int | None:
        stmt = (
            select(func.count())
            .select_from(DecisionJournalEntryRow)
            .where(
                DecisionJournalEntryRow.account_id == account_id,
                DecisionJournalEntryRow.event_type == event_type,
                DecisionJournalEntryRow.created_at >= start,
                DecisionJournalEntryRow.created_at < end,
            )
        )
        if scope_ids:
            stmt = stmt.where(DecisionJournalEntryRow.instrument_id.in_(scope_ids))
        try:
            return int(await session.scalar(stmt) or 0)
        except Exception:  # noqa: BLE001 — fuente ilegible: hueco declarado.
            return None

    async def _count_top3() -> int | None:
        stmt = (
            select(func.count())
            .select_from(Top3OpportunityRow)
            .where(
                Top3OpportunityRow.run_id.like(f"top3-{account_id}-%"),
                Top3OpportunityRow.created_at >= start,
                Top3OpportunityRow.created_at < end,
            )
        )
        if scope_ids:
            stmt = stmt.where(Top3OpportunityRow.asset_id.in_(scope_ids))
        try:
            return int(await session.scalar(stmt) or 0)
        except Exception:  # noqa: BLE001 — fuente ilegible: hueco declarado.
            return None

    async def _count_risked_reservations() -> int | None:
        stmt = (
            select(func.count())
            .select_from(PortfolioReservationRow)
            .where(
                PortfolioReservationRow.account_id == account_id,
                PortfolioReservationRow.created_at >= start,
                PortfolioReservationRow.created_at < end,
                PortfolioReservationRow.reserved_risk.is_not(None),
            )
        )
        if scope_ids:
            stmt = stmt.where(PortfolioReservationRow.instrument_id.in_(scope_ids))
        try:
            return int(await session.scalar(stmt) or 0)
        except Exception:  # noqa: BLE001 — fuente ilegible: hueco declarado.
            return None

    return {
        "SIGNAL": await _count_event("auto_entry_decision"),
        "TOP_N": await _count_top3(),
        "RISK": await _count_risked_reservations(),
        "ORDER": await _count_event("auto_entry_order"),
        "SETTLEMENT": await _count_event("auto_cycle_settlement"),
    }

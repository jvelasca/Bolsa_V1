"""DS-03 / OR-4 — copy ES del veto de apertura (``POST /portfolio/trade``).

El gate devolvía ``403 {"detail": "risk_veto"}`` y la UI no podía decir *por qué*
ni *qué hacer*: el usuario veía «no funciona». Aquí el motivo del Risk Engine se
traduce a una frase accionable y se conserva la lista cruda de ``reasons`` para
clientes API (el frontend decide si ofrece «Adoptar»).

Contrato: ``{"code": "risk_veto", "message": <copy>, "reasons": [...]}``.
"""

from __future__ import annotations

from typing import Any

_FALLBACK = (
    "La apertura no pasa el gate de riesgo. Revisa el motivo y reintenta."
)

# Prefijo del reason → copy accionable. El primero que casa gana.
_COPY: tuple[tuple[str, str], ...] = (
    (
        "account_mandate:no_open_tenure",
        "Falta un mandato abierto para este instrumento: adopta una estrategia "
        "(Finalista TOP #1) y vuelve a dar la orden.",
    ),
    (
        "account_mandate:unavailable",
        "No se pudo comprobar el mandato de la cuenta. Reintenta en unos segundos.",
    ),
    (
        "reconciliation:lifecycle_lag",
        "El evento de lifecycle del último fill aún se está aplicando (lag). "
        "Espera unos segundos y reintenta.",
    ),
    (
        "reconciliation:lifecycle_drift",
        "PositionState y lifecycle no cuadran para esta cuenta (drift). La "
        "apertura queda bloqueada hasta reconciliar: revisa Integridad → "
        "lifecycle.",
    ),
    (
        "reconciliation:lifecycle_blocked",
        "Hay eventos de lifecycle muertos en el outbox (blocked). Reintenta o "
        "requeue los muertos en Integridad antes de abrir.",
    ),
    (
        "reconciliation:portfolio_drift",
        "La cartera y el ledger no cuadran. Reconciliación manual necesaria "
        "antes de abrir posiciones.",
    ),
    (
        "reconciliation:live_unavailable",
        "El ledger LIVE no está disponible; el venue no permite abrir.",
    ),
    (
        "reconciliation:live_drift",
        "El ledger LIVE no cuadra con el bróker real: apertura bloqueada.",
    ),
    (
        "incident:unresolved",
        "Hay un incidente operativo abierto en la cuenta. Resuélvelo en "
        "Incidentes antes de abrir posiciones.",
    ),
    (
        "data_freshness:",
        "Los datos del valor están obsoletos (DS-05). Sincroniza el instrumento "
        "y reintenta.",
    ),
    (
        "kill_switch",
        "El kill switch de riesgo está activo: no se abren posiciones.",
    ),
)


def describe_opening_veto(reasons: tuple[str, ...] | list[str]) -> dict[str, Any]:
    """``{"code", "message", "reasons"}`` para el ``detail`` del 403."""
    normalized = [str(r).strip() for r in reasons if str(r).strip()]
    message = _FALLBACK
    for reason in normalized:
        lowered = reason.lower()
        for prefix, copy in _COPY:
            if lowered.startswith(prefix):
                message = copy
                break
        else:
            continue
        break
    return {
        "code": "risk_veto",
        "message": message,
        "reasons": normalized,
    }


__all__ = ["describe_opening_veto"]

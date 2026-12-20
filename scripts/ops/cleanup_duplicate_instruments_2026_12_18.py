"""Limpieza puntual e idempotente de instrumentos duplicados que bloquean DÍA-D.

Contexto (auditoría 2026-12-18):
- ``a602b52b7b3a4c2486b0e6c60`` es Sanofi (``SAN.PA``, FR, Healthcare) pero estaba
  dado de alta con ``symbol='SAN'`` y ``name='SAN'``, chocando con Banco Santander
  (``cmvqgdwcp0000xn4gvuf7pqvl``, BME). Se corrige su identidad a ``SAN.PA`` / ``Sanofi``
  conservando su fila activa, barras, ensayos y membresías de listas.
- ``fe401049c989432dbae2ec3bd`` es un duplicado de BBVA (``NYQ``, US, sin top de
  estrategia, sin trials PIT ni observación sectorial). Se marca ``is_active=false``
  y se retira de ``instrument_list_items`` (p. ej. lista ESTUDIO), conservando su
  histórico OHLCV y sin tocar artefactos de evidencia.

Idempotente: se puede ejecutar repetidamente; solo cambia lo que aún no cumple.

Uso:
    python scripts/ops/cleanup_duplicate_instruments_2026_12_18.py            # dry-run
    python scripts/ops/cleanup_duplicate_instruments_2026_12_18.py --apply    # ejecuta
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[2]

sys.path.insert(
    0, str(_ROOT / "packages" / "py" / "infrastructure" / "src")
)

from sqlalchemy import text  # noqa: E402

SANOFI_ID = "a602b52b7b3a4c2486b0e6c60"
SANOFI_SYMBOL = "SAN.PA"
SANOFI_NAME = "Sanofi"
BBVA_DUPLICATE_ID = "fe401049c989432dbae2ec3bd"


def _load_env() -> None:
    from dotenv import load_dotenv

    env_path = _ROOT / ".env"
    if env_path.exists():
        load_dotenv(env_path, override=False)


async def _snapshot(session: Any) -> dict[str, Any]:
    rows = (
        await session.execute(
            text(
                "SELECT id, symbol, name, exchange, country, currency, sector, "
                "yahoo_symbol, is_active FROM instruments WHERE id = ANY(:ids)"
            ),
            {"ids": [SANOFI_ID, BBVA_DUPLICATE_ID]},
        )
    ).fetchall()
    instruments = {str(r[0]): tuple(r) for r in rows}
    list_rows = (
        await session.execute(
            text(
                "SELECT instrument_id, list_id, id FROM instrument_list_items "
                "WHERE instrument_id = ANY(:ids) ORDER BY instrument_id, list_id"
            ),
            {"ids": [SANOFI_ID, BBVA_DUPLICATE_ID]},
        )
    ).fetchall()
    memberships: dict[str, list[tuple[str, str]]] = {
        SANOFI_ID: [],
        BBVA_DUPLICATE_ID: [],
    }
    for instrument_id, list_id, item_id in list_rows:
        memberships.setdefault(str(instrument_id), []).append(
            (str(list_id), str(item_id))
        )
    return {"instruments": instruments, "memberships": memberships}


async def _apply(session: Any) -> dict[str, Any]:
    # Fail-closed: no pisar otra fila si ya existe un SAN.PA con el mismo exchange.
    sanofi_row = (
        await session.execute(
            text("SELECT exchange FROM instruments WHERE id = :id"),
            {"id": SANOFI_ID},
        )
    ).first()
    exchange = str(sanofi_row[0]) if sanofi_row is not None else "UNKNOWN"
    collision = (
        await session.execute(
            text(
                "SELECT id FROM instruments WHERE symbol = :symbol "
                "AND exchange = :exchange AND id <> :id"
            ),
            {
                "symbol": SANOFI_SYMBOL,
                "exchange": exchange,
                "id": SANOFI_ID,
            },
        )
    ).first()
    if collision is not None:
        raise RuntimeError(
            f"conflicto de identidad SAN.PA: ya existe instruments.id={collision[0]}"
        )

    updated_sanofi = await session.execute(
        text(
            "UPDATE instruments SET symbol = :symbol, name = :name, "
            "updated_at = now() WHERE id = :id "
            "AND (symbol IS DISTINCT FROM :symbol OR name IS DISTINCT FROM :name)"
        ),
        {
            "symbol": SANOFI_SYMBOL,
            "name": SANOFI_NAME,
            "id": SANOFI_ID,
        },
    )
    deactivated_bbva = await session.execute(
        text(
            "UPDATE instruments SET is_active = false, updated_at = now() "
            "WHERE id = :id AND is_active IS TRUE"
        ),
        {"id": BBVA_DUPLICATE_ID},
    )
    deleted_memberships = (
        await session.execute(
            text(
                "DELETE FROM instrument_list_items WHERE instrument_id = :id "
                "RETURNING list_id, id"
            ),
            {"id": BBVA_DUPLICATE_ID},
        )
    ).fetchall()
    return {
        "sanofi_updated": int(updated_sanofi.rowcount or 0),
        "bbva_deactivated": int(deactivated_bbva.rowcount or 0),
        "bbva_memberships_removed": [
            (str(list_id), str(item_id))
            for list_id, item_id in deleted_memberships
        ],
    }


def _sanity_verify(after: dict[str, Any]) -> dict[str, bool]:
    sanofi = after["instruments"].get(SANOFI_ID)
    bbva = after["instruments"].get(BBVA_DUPLICATE_ID)
    return {
        "sanofi_symbol": bool(
            sanofi is not None and str(sanofi[1]) == SANOFI_SYMBOL
        ),
        "sanofi_name": bool(sanofi is not None and str(sanofi[2]) == SANOFI_NAME),
        "sanofi_active": bool(sanofi is not None and bool(sanofi[8])),
        "bbva_inactive": bool(bbva is not None and not bool(bbva[8])),
        "bbva_no_memberships": len(
            after["memberships"].get(BBVA_DUPLICATE_ID, [])
        )
        == 0,
    }


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Ejecuta la limpieza (sin esta bandera es solo dry-run).",
    )
    args = parser.parse_args()

    _load_env()
    from bolsa_infrastructure.config import get_settings
    from bolsa_infrastructure.database.session import create_engine, create_session_factory

    get_settings.cache_clear()
    settings = get_settings()
    engine = create_engine(settings)
    try:
        factory = create_session_factory(engine)
        async with factory() as session:
            before = await _snapshot(session)
            print("Estado actual:")
            for instrument_id, row in sorted(before["instruments"].items()):
                print(f"  {instrument_id}: {row}")
            for instrument_id, rows in sorted(before["memberships"].items()):
                print(f"  memberships {instrument_id}: {rows}")
            if not args.apply:
                print(
                    "\n[DRY-RUN] Nada modificado. Repite con --apply para ejecutar."
                )
                return 0

            try:
                result = await _apply(session)
                # Postcondiciones dentro de la transacción: si fallan, rollback
                # completo antes de confirmar (nada parcial en BD).
                after = await _snapshot(session)
                checks = _sanity_verify(after)
                if not all(checks.values()):
                    await session.rollback()
                    print(
                        f"\nABORTADO: verificación posterior falló: {checks}; "
                        "rollback ejecutado, cambios no confirmados.",
                        file=sys.stderr,
                    )
                    return 1
                await session.commit()
            except Exception as exc:  # noqa: BLE001 — rollback explícito y error visible
                await session.rollback()
                print(
                    f"\nERROR: limpieza abortada y rollback ejecutado: "
                    f"{type(exc).__name__}: {exc}",
                    file=sys.stderr,
                )
                return 1

            print("\n[APLICADO]")
            print(f"  Sanofi ({SANOFI_ID}) actualizado: {result['sanofi_updated']}")
            print(f"  BBVA duplicado ({BBVA_DUPLICATE_ID}) desactivado: {result['bbva_deactivated']}")
            print(
                "  Membresías de lista retiradas del BBVA duplicado: "
                f"{result['bbva_memberships_removed']}"
            )
            print("\nEstado posterior:")
            for instrument_id, row in sorted(after["instruments"].items()):
                print(f"  {instrument_id}: {row}")
            return 0
    finally:
        await engine.dispose()


def _entrypoint() -> int:
    if sys.platform == "win32" and hasattr(asyncio, "Runner"):
        with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
            return runner.run(main())
    return asyncio.run(main())


if __name__ == "__main__":
    raise SystemExit(_entrypoint())

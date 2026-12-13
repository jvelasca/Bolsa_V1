# Evidence pack — `v2.88.229-beta` / package `2.11.229-beta`

**Fecha:** 2026-12-13  
**Ámbito:** cierre obs. **1–3** del veredicto post-`v2.88.228-beta` (Sim Walk S3) +
corrector **ruff I001** en el sello.

## Qué cierra

1. **`barsSource` no falsificable:** `_reject_untrusted_bars_source` rechaza cualquier
   `barsSource` distinto de `client_supplied` en el POST. Solo el worker, al cargar
   OHLCV, pasa `execution_bars_source=postgres`; `execute_sim_walk_pack` recibe el origen
   por parámetro `bars_source`.
2. **Topes Postgres:** `MAX_BARS_PER_SYMBOL` aplica también cuando el servidor carga
   barras; defensa en profundidad en `_resolve_pack`.
3. **Fencing de intento:** `complete`, `fail` y `mark_cancelled` aceptan
   `expected_attempt`, comprueban `running` + intento, devuelven `bool`; el worker
   registra `attempt_mismatch` si perdió el lease.
4. **Watcher resiliente:** captura excepciones, `logger.exception`, reintento tras 1 s.
5. **Ruff I001:** orden de imports alineado con `uv run ruff` 0.16.x del CI
   (`dia_d_sim_run_repository.py`, `dia_d_sim_run_worker.py`, `dia_d_sim_runs.py`).

## Invariantes

- Dinero VIRTUAL · cero writes a política activa / libro durable.
- Workers AUTO OFF · Sim Walk worker **OFF** (`DIA_D_SIM_RUN_WORKER_ENABLED=false`).
- Alembic head `074_dia_d_sim_runs` (**sin** migración nueva).
- Modo A only · `honestyLabel=hindsight` · schema `dia-d-sim-walk-v5`.

## Gates locales (medidos pre-sello)

```
pnpm lint:py          → All checks passed!
pnpm imports:py       → 4 kept, 0 broken
uv run pytest packages/py/application/tests/test_dia_d_sim_runs.py \
              apps/api-python/tests/test_dia_d_sim_run_worker.py
→ 21 passed
```

Commit funcional de producto: `c3fa5680` (incluido en el árbol del sello).

## Veredicto PASS (auditoría externa, 2026-12-13)

**PASS.** Tag `v2.88.229-beta` en `ffaea229`. Release tag CI
[49141631458](https://github.com/jvelasca/Bolsa_V1/actions/runs/49141631458)
verde (14 jobs, incl. `python` y `certify`). Diff funcional `c3fa5680` → tag:
reordenación I001 en `dia_d_sim_run_worker.py`, `dia_d_sim_runs.py` y
`dia_d_sim_run_repository.py` (producto) + el mismo patrón en scripts `v2_*`.
Playwright integrado opt-in, no ejecutado (habitual).

El sello **queda cerrado**. Siguiente acto de producto: **S4** (UI).

## Deuda conocida (no bloquea 229)

- `set_progress` / `touch_heartbeat` sin fencing de intento.
- `expected_attempt=None` salta el fencing (solo el worker pasa valor hoy).
- Vigilante reintenta sin tope ante excepción persistente.
- `edge` constante, sin `TradingCost`, sin recuento fallos proveedor (219).
- Cada sello re-ancla el pin de ventana (`chore(window)` extra; no bloquea).

## Refs

- [Entrega auditoría](../../entrega-auditoria-externa-v2.88.229-beta-2026-12-13.md)
- Padre verde [`v2.88.228`](../v2.88.228/README.md) · harden [`v2.88.227`](../v2.88.227/README.md)
- [ADR-056](../../../adr/056-dia-d-sim-walk.md)
- CHANGELOG `2.11.229-beta`
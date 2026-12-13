# Evidence pack — `v2.88.227-beta` / package `2.11.227-beta`

**Fecha:** 2026-12-13  
**Ámbito:** endurecimiento S3 Sim Walk — observaciones **1–4** del veredicto PASS de
`v2.88.226-beta` (antes de activar el worker en ningún entorno).

## Qué cierra

1. **`fail_exhausted`:** runs `queued`/`running` con latido caducado y
   `attempt >= max_attempts` → `failed` + `error=max_attempts_exceeded:<n>`;
   libera el índice único parcial de run activo por cuenta. El worker lo llama
   **antes** de `claim_next` (espejo H-145-5 / auto_ops).
2. **Latido de lease:** `touch_heartbeat` + vigilante periódico (~15–30s,
   `stale/4` acotado) independiente del progreso por día; el watcher arranca
   antes del resolve OHLCV.
3. **Topes POST + `barsSource`:** universo/exec/bars ≤ 64 símbolos; ≤ 800
   barras/símbolo y ≤ 2 MB JSON en packs de cliente; claves ⊆ `universe`.
   Artefacto: `barsSource=client_supplied` | `postgres:ohlcv_bars`.
4. **Estado final por `aborted`:** `complete` / worker no etiquetan
   `cancelled` solo por `cancelRequested` si el run terminó limpio.

## Invariantes

- Dinero VIRTUAL · cero writes a política activa / libro durable.
- Workers AUTO OFF · Sim Walk worker **OFF** (`DIA_D_SIM_RUN_WORKER_ENABLED=false`).
- Alembic head `074_dia_d_sim_runs` (**sin** migración nueva).
- Modo A only · `honestyLabel=hindsight` · schema `dia-d-sim-walk-v5`.

## Gates locales (medidos pre-sello)

```
pytest packages/py/application/tests/test_dia_d_sim_runs.py \
       packages/py/application/tests/test_dia_d_sim_walk.py \
       packages/py/application/tests/test_dia_d_sim_signal_provider.py \
       packages/py/application/tests/test_dia_d_sim_walk_metrics.py \
       apps/api-python/tests/test_dia_d_sim_run_worker.py \
       apps/api-python/tests/test_scheduler_worker.py
→ 74 passed

ruff + mypy (ficheros tocados) OK
```

## Refs

- [Entrega auditoría](../../entrega-auditoria-externa-v2.88.227-beta-2026-12-13.md)
- [ADR-056](../../../adr/056-dia-d-sim-walk.md)
- CHANGELOG `2.11.227-beta`
- Padre verde [`v2.88.226`](../v2.88.226/README.md) · producto S3 [`v2.88.223`](../v2.88.223/README.md)

# Acta de observación operativa: `autoWorkerEnabled=true` en `scheduler-heartbeat.json`

- **Campaña:** `validation_campaigns/auto-observacion-launcher-2026-12-29/`
- **Fecha de muestreo (UTC):** 2026-12-29T13:18:22.070997Z
- **Modo:** solo lectura. No se arrancaron, detuvieron ni reconfiguraron procesos; no se tocaron `.env`, código, tags ni campañas existentes.
- **Árbol:** HEAD `442c6dabe5c6f0d9961d45f14e8174d88ac99dca`; únicamente se añade esta campaña nueva.

## Veredicto

`OBSERVACION_ACLARADA_SIN_CAMBIO_DE_GOBERNANZA`

El `autoWorkerEnabled=true` del latido es una **declaración de configuración** leída del entorno del proceso `scheduler_worker` que emitió el latido, no una prueba de que exista un worker AUTO ejecutándose, ni una autorización operativa. La causa técnica identificada es un **subproceso `scheduler_worker` lanzado por tests de `pnpm test:py` (run 2)** que fija `AUTO_SIMULATION_WORKER_ENABLED=1` y escribe el latido en el `logs/agent/scheduler-heartbeat.json` del repo. El test concreto no es determinable con los logs persistidos del run; hay dos candidatos en el repo y rastro de ejecución de uno de ellos en el log del run 2.

## Tres estados separados

| Estado | Evidencia | Interpretación |
|---|---|---|
| `autoWorkerEnabled=true` | Latido `2026-12-29T12:51:11.744046+00:00`, pid `18096`; `scheduler_worker.py#L174-L185` escribe `auto_runtime_snapshot()["workerEnabled"]`. | El proceso scheduler tenía la variable `AUTO_SIMULATION_WORKER_ENABLED` activa en su entorno al emitir el latido. No es un campo de "worker corriendo". |
| Worker/proceso ausente | PID `18096` no vivo en el muestreo (edad del latido 1630,327 s); sin procesos scheduler, worker, API, node `run-dev`; puertos 8000/5173/3002 sin listeners. | No hay evidencia de un worker AUTO operando ahora. |
| `activationAllowed=false` | `/api/health` en el smoke del 2026-12-29: `dia_d_sim_worker.activationAllowed=false`; `auto_runtime.worker_enabled=false` ("AUTO apagado"); `worker_scheduler` degradado por "scheduler sin latido reciente" con `at=2026-12-29T12:51:11.744046+00:00`. | La autorización operativa sigue denegada; no se eleva AUTO/PAPER ni se abre Ola 2. |

## Significado del campo

- El bucle de latido de `apps/api-python/src/bolsa_api/workers/scheduler_worker.py#L174-L185` publica `autoWorkerEnabled = bool(auto_runtime_snapshot()["workerEnabled"])`.
- `auto_runtime_snapshot()` (`apps/api-python/src/bolsa_api/auto_runtime.py#L54-L59`) solo lee el entorno en ese instante (`AUTO_SIMULATION_WORKER_ENABLED`, default `False`). No comprueba tareas/workers vivos.
- El arranque real de `AutoSimulationWorker` está condicionado a `sim_worker_enabled()` (`apps/api-python/src/bolsa_api/background/auto_worker_runtime.py#L1854-L1858`); si el flag está apagado devuelve `None` y registra `AUTO apagado`/`desactivado`.
- `diaDWorkerRunning=true` del latido sí refleja que el task de DÍA-D arrancó en ese proceso scheduler; es coherente con `DIA_D_SIM_RUN_WORKER_ENABLED=true` en `.env`. No existe un campo análogo `autoWorkerRunning`.

## Origen técnico del `true`

1. `apps/api-python/src/bolsa_api/process_heartbeat.py#L27-L54`: `heartbeat_dir()` usa `BOLSA_PROCESS_HEARTBEAT_DIR` si está definido; si no, `<repo>/logs/agent`. El latido almacenado tiene `role=scheduler`, `pid=18096`.
2. Dos tests lanzan el proceso real `python -m bolsa_api.workers.scheduler_worker` con `AUTO_SIMULATION_WORKER_ENABLED=1` y **no** sobrescriben `BOLSA_PROCESS_HEARTBEAT_DIR`:
   - `apps/api-python/tests/test_a9_scheduler_process_pg_zero_human.py` (líneas 570 y 820; spawn en 598 y 847).
   - `apps/api-python/tests/test_golden_day_v2_process_pg.py` (línea 820; spawn en 869).
   - Búsqueda en el repo: solo `apps/api-python/tests/test_dia_d_sim_worker_status.py` define `BOLSA_PROCESS_HEARTBEAT_DIR` (tests unitarios con `tmp_path`); no hay override en `conftest.py` ni en estos tests.
3. Ventana temporal: el run 2 de `pnpm test:py` corrió de `2026-12-29T12:38:23.2667906Z` a `2026-12-29T12:53:05.4825123Z`; el latido `12:51:11.744046Z` cae dentro de ese intervalo. El log `validation_campaigns/auto-p0-cierre-2026-12-29/logs/test-py-run2.out.log` contiene warnings de `test_golden_day_v2_process_pg.py:66`.
4. El perfil del launcher no explica el valor: el launcher ejecuta `scripts/run-dev.mjs` (`apps/launcher/bolsa_launcher/supervisor.py#L430-L436`), que carga `.env` sin pisar el entorno (`scripts/run-dev.mjs#L19`) y no inyecta `AUTO_SIMULATION_WORKER_ENABLED`; el perfil que lo inyecta es `pnpm dev:auto` (`scripts/run-dev-auto.mjs#L28-L50`), no invocado por el launcher. No hay `logs/dev` ni `logs/agent/dev.json` ni listeners de la APP.
5. Búsqueda en terminales (`terminals/`): sin coincidencias. En transcripciones recientes: sin comandos de arranque de `dev:auto` ni exportación de la variable; solo lecturas/ediciones de código y menciones posteriores al latido.

**Limitación:** los logs persistidos del run 2 no guardan timestamps por test ni el nombre del subproceso que escribió el último latido; el test exacto (entre los dos candidatos) no queda determinado. La conclusión de que procede de un subproceso de test no depende de cuál de los dos sea.

## Contraste con la configuración efectiva del launcher

- `apps/launcher/bolsa_launcher/probes.py#L344` calcula `snap.auto_sim_enabled = _truthy(_env_flag("AUTO_SIMULATION_WORKER_ENABLED", "0"))`; `_env_flag` (`probes.py#L240-L255`) lee primero el entorno del launcher y luego `.env`, con default `"0"`.
- En el muestreo: variable ausente en Proceso/Usuario/Máquina y en `.env`; `.env` solo contiene `DIA_D_SIM_RUN_WORKER_ENABLED=true` entre los flags relevantes. Por tanto, la lectura efectiva del launcher es **OFF**.
- El campo del latido es una lectura independiente del entorno del proceso scheduler, no del launcher. Coherente con: launcher vivo (PID 25420/13420, `launch.pyw`, iniciado 2026-12-28T16:42:08Z) sin stack APP activo.

## Registro de solo lectura

- Snapshot: `artifacts/snapshot-solo-lectura.json`.
- Rastreo de origen y contraste launcher: `artifacts/origen-y-contraste.json`.
- La verificación `hash` SHA-256 de los artefactos está en `hashes.sha256`.

## Invariantes de gobernanza (sin cambios)

Gate 0 PIT `BLOCKED`; Ruta B `NO AUTORIZADA`; Ola 2 `NO AUTORIZADA`; `activationAllowed=false`; AUTO/PAPER/LIVE OFF; dinero virtual; Ola 1 con cierre parcial 3/7 y `wave1ClosureApplied=false`; matriz histórica intacta (`0/65`); P0 con `p0Certified=false`. Esta acta no constituye decisión humana de gobernanza ni autoriza activación.

## Hallazgo de higiene derivado (no corregido, fuera de alcance)

Los tests que lanzan `scheduler_worker` sin aislar `BOLSA_PROCESS_HEARTBEAT_DIR` escriben el latido en `logs/agent/scheduler-heartbeat.json` del repo (efecto lateral). Se documenta para una futura corrección separada; no se modifica código en esta campaña.

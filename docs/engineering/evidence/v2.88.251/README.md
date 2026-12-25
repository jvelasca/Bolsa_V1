# Evidence pack — `v2.88.251-beta` / package `2.11.251-beta`

**Fecha:** 2026-12-22  
**Ámbito:** sello corrector posterior al dictamen preliminar **NO CERTIFICABLE** de
[`v2.88.250-beta`](../v2.88.250/README.md). Ese tag **no se mueve**.  
**Rama:** `feat/dia-d-por-valor-simulador`. **`main` no se mueve.** PR [#133](https://github.com/jvelasca/Bolsa_V1/pull/133) permanece OPEN.

## Qué sella

1. **Custodia de `.250`.** Tag anotado `v2.88.250-beta` → `444760fa0457091efd12e1c09efb2605c9fb951b`. Release tag CI [`51045833600`](https://github.com/jvelasca/Bolsa_V1/actions/runs/51045833600) rojo en `lifecycle-pg`, `playwright (mock E2E)` y `certify`. El cuerpo de la GitHub Release de `.250` cita ese rojo. El expediente versionado en `444760fa` no se reescribe.
2. **Playwright mock PIT.** Preflight certificable para `universe=value` y `universe=estudio`. Caso E2E negativo: preflight ausente, incompleto o `ok=false` deja `value-dia-d-sim-launch` deshabilitado. El fail-closed **no** se relaja.
3. **Lifecycle PG.** Tests A9/zero-human pinean `AUTO_ENGINE_SIM_V2=0` y `AUTO_ENGINE_SIM_REAL_PRICE=0`. Seed FA PIT en instrumentos sintéticos. Jobs offline ignoran esos ficheros para que el certificador sea el job PG con fail-if-skipped.
4. **Worker DÍA-D.** Estado en `GET /api/dia-d-sim/worker-status` y componentes de `/api/health`. `POST /api/dia-d-sim/runs` → 409 `dia_d_worker_unavailable` si no puede procesar. UI fail-closed. Default de producto **OFF**.
5. **Arranque.** `/api/health/ready`, latidos `logs/agent/{scheduler,queue}-heartbeat.json`, supervisión de workers, `.env` antes de `dev:auto`, caché Alembic con identidad de BD, aborto de BD remota, `freePort` acotado a Bolsa.
6. **Lanzador Qt.** Código, iconos, `requirements.txt`, `launch.pyw`, `scripts/launch-bolsa.*`, script `pnpm launcher`. **Iniciar APP** = `node scripts/run-dev.mjs`. Compose `restart: "no"`. Sin `.venv` ni `.env`.
7. **Limpieza BBVA.** Reconciliación antes del commit; rollback si falla. Este acto no ejecuta `--apply`.

## Evidencia local (2026-12-22)

| Comprobación | Resultado local |
| --- | --- |
| Lifecycle PG scheduler | 4 passed |
| Playwright mock DÍA-D | 10 passed |
| Vitest panel/simulador | 58 passed |
| Pytest worker/limpieza/DÍA-D/health | 49 passed |
| `node scripts/run-dev.mjs` | `/api/health/ready` `ready`; workers vivos; `logs/agent/dev.json` `ready` |
| UI `/auto/simular-valor` BBVA | PIT `data-ready=true`; launch no encola sin confirmar política |
| Acceso Mercado → DÍA-D | enlace `from=mercado` abre el simulador del valor |

Esas cifras son locales. El certificador remoto es el CI del tag.

## Fuera de alcance

Ver [`residual-out-of-scope.md`](residual-out-of-scope.md).

## Invariantes

- **DINERO VIRTUAL.** `activationAllowed=false`. Workers AUTO/PAPER **OFF**.
- Worker DÍA-D **OFF** por defecto de producto. Un `.env` local puede encenderlo; no se versiona.
- Sin órdenes reales. Sin promoción de estrategias.
- PR #133 no fusionada. `main` = `04796120` / `v2.88.247-beta`.
- Tag `.250` inmóvil.

## Refs

- [Entrega auditoría](../../entrega-auditoria-externa-v2.88.251-beta-2026-12-22.md)
- [Dictamen `.250`](../../dictamen-preliminar-v2.88.250-beta-2026-12-22.md)
- [Expediente Qt previo](../../lanzador-qt-expediente-local-2026-12-22.md)
- [ADR-056](../../../adr/056-dia-d-sim-walk.md)
- Padre histórico [`v2.88.250`](../v2.88.250/README.md)

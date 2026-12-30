# Acta de recuperación de evidencia P0 / smoke UI

- **Campaña:** `auto-recuperacion-evidencia-p0-2026-12-29`
- **Fecha de búsqueda:** 2026-12-29 (UTC)
- **Naturaleza:** búsqueda de solo lectura previa a regenerar evidencia. No modifica código, `.env`, tags, campañas históricas ni gobernanza.
- **Objetivo:** localizar los artefactos originales íntegros de (a) las dos ejecuciones consecutivas de `pnpm test:py` comunicadas como `8490 passed, 14 skipped, 0 fallos` y (b) el smoke UI comunicado (7 rutas HTTP 200, 17/17 secciones de Ayuda, 0 errores de consola) antes de crear un paquete nuevo.

## 1. Sujeto y huella

| Elemento | Valor |
| --- | --- |
| `HEAD` | `442c6dabe5c6f0d9961d45f14e8174d88ac99dca` |
| Rama | `feat/adr-059-2-demo-empirica` |
| Árbol local (antes de esta campaña) | 32 entradas: 19 modificadas, 2 eliminadas, 11 sin trackear; 0 staged |
| `dirtyDiffHash` comunicado por la auditoría previa | `a4ca255634c483c6419b57c2e2e9de5200e86d03` (`git diff HEAD --binary \| git hash-object --stdin`) |
| `.env` | Intacto; `DIA_D_SIM_RUN_WORKER_ENABLED=true`; `activationAllowed=false` |

## 2. Fuentes inspeccionadas

| Fuente | Hash SHA-256 / referencia | Resultado |
| --- | --- | --- |
| `logs/agent/events.log` (original, copiado a `artifacts/agent-events-original.log`) | `937af857670b2d9d8c0712f71bb0900556f9d631ab3adcbda8b6ec991fafae41` | 6 líneas, 2026-12-29T09:15:31Z–09:15:38Z: una ejecución de ~7 s del runner sobre `bolsa_v1_test_my8hqk2g_7c7542`; conexiones efímera 0/0 máx. 0; `bolsa_v1` máx. 0; base eliminada. No contiene resultado de pytest. **No es una campaña de 8.490 tests.** |
| `validation_campaigns/auto-recuperacion-evidencia-p0-2026-12-29/artifacts/agent-events-original.log` | copia fiel del anterior | Conserva la única evidencia original del runner localizada. |
| Transcripción de agente `e7e8f6e2-1945-48cb-b3d4-a78d7e8c103c.jsonl` | `d70b15e38136afcfbc480742a1d0477f5479771664ed9eb462d261f147bbf2e3` | Contiene los comandos y resúmenes del Incremento 4, la escritura y ediciones del script `logs/tests/smoke-ui.mjs`, y referencias a `logs/tests/isolated-run-2.out.log`, `smoke-ui-results.json`, `smoke-api.log`, `smoke-web.log`, `web-full.out.log` y `web-full-2.out.log`. **No contiene la salida completa de las dos ejecuciones ni el JSON de resultados del smoke** (los ficheros se eliminaron en la limpieza posterior). |
| Transcripción de agente `ff2444de-6892-4de6-aef5-272daceab48e.jsonl` | `1f529434ca2ca23bb1609af2ba810dcb3596ce7f8676f6ae87ade901056e11c1` | Auditoría de solo lectura posterior; confirma la ausencia de `validation_campaigns/auto-rebaseline-2026-12-28` y de evidencia nueva. |
| `apps/api-python/.pytest_cache/v/cache/{lastfailed,nodeids}` | metadatos mutables de caché | `lastfailed` (4.088 bytes, 2026-12-29 08:46 local) y `nodeids` (245.739 bytes, 2026-12-29 10:15 local): solo listas de IDs; no contienen salida íntegra ni recuento de ejecución. No son evidencia de campaña. |
| `logs/tests/` | directorio existente, **vacío** | Los ficheros creados durante el Incremento 4 (`isolated-run-2.out.log`, `.err.log`, `smoke-ui-results.json`, `smoke-api.log`, `smoke-web.log`, `web-full.out.log`, `web-full-2.out.log`) fueron eliminados en la limpieza. |
| Papelera de reciclaje de Windows | inspeccionada | Sin coincidencias de `isolated-run`, `smoke-ui`, `smoke-api`, `smoke-web`, `web-full` ni `logs/tests` de este repositorio. |
| `%TEMP%` y `pytest-of-josea` | inspeccionado antes de la regeneración | Sin salidas completas de las campañas originales; `pytest-of-josea` se recrea en cada ejecución de pytest y no conserva resultados históricos. |
| Terminales de agente `268000.txt` | `7eba75765c08117496e7cab73d863227b27503f25d709b38c4e0c1023c7601c6` | Ejecución previa del 2026-12-28: `4 failed, 8475 passed, 14 skipped` en 915,68 s con `pnpm test:py` antiguo (sin aislamiento). **No es una de las dos ejecuciones objetivo** y precede a F-01. |
| Terminales `268001.txt`, `268002.txt`, `268003.txt` | `2e4b4b1bca03ad2ec0be4545bbb78e48279e08e26954596e262d1532a7ce7f69`, `7494d34ca4ec4277ec8f3cf91daa90fa99c71ab77a7ebda3cd1a10bb94a6549e`, `73eea29a4429a304d27feeff8afb1569a1a10f81682a7264b6803850bb3be9f2` | Inventario de scripts; dos ejecuciones de `test_pg_isolation_guard.py` con 11 passed en ~7 s cada una. **No son la suite completa.** |
| Terminales `51026.txt`, `51027.txt` | `c77a95824568e9a38573684cfbafbb6dafbeb15d32000afceb1439539a4c8d38`, `fe1886c95a2bfd0542f5c42179799cca23f45557edc289a4327ae1805b58695a` | Búsquedas de inventario de Estudios y de scripts/docs Ola 1/Ola 2; sin salida de las campañas. |
| `docs/engineering/auditoria-ayuda-2026-12-28.md` | `ea8c765f5374758a578be44fe6aa0975981c94ad8c38f6182428d4071ce15e22` | §8.4 resume los resultados comunicados; es documentación derivada, no el artefacto de ejecución. |
| `docs/engineering/evidence/*`, `operability_runs/*`, `evidence_runs/*`, `evidence_validations/*` | barrido por fecha | Sin artefactos nuevos de P0/smoke del 2026-12-29 (solo `operability_runs/window-runs/day-watch.*` del motor DÍA-D, ajenos a esta evidencia). |
| `validation_campaigns/auto-rebaseline-2026-12-28` | ausente | No existía campaña de re-baseline ni `auto-wave1-cierre-2026-12-28`; las campañas más recientes son del 2026-12-18. |

## 3. Veredicto por artefacto

| Artefacto original exigido | Estado de recuperación | Motivo |
| --- | --- | --- |
| Salida íntegra de la ejecución 1 de `pnpm test:py` (8.490 tests) | **AUSENTE** | No existe el log completo; solo resumen comunicado en texto/transcripción. |
| Salida íntegra de la ejecución 2 de `pnpm test:py` (8.490 tests) | **AUSENTE** | Ídem anterior. |
| Evidencia de identidad de bases, conexiones prohibidas y limpieza de ambas ejecuciones | **PARCIAL / NO VINCULABLE** | Solo consta una línea de `events.log` de una ejecución corta (~7 s) no asociada a las dos suites completas; falta el vínculo SHA/comando/configuración/salida. |
| Resultados íntegros del smoke UI (rutas, estados HTTP, contenido, 17 secciones, errores de consola) | **AUSENTE** | `logs/tests/smoke-ui-results.json` fue eliminado; solo queda el resumen en la auditoría y la transcripción. |
| Script del smoke UI | **RECUPERABLE COMO FUENTE SECUNDARIA** | Reconstruido a partir de la escritura y ediciones registradas en la transcripción (`artifacts/original-smoke-ui-script-from-transcript.mjs` y `artifacts/reconstructed-final-smoke-ui-script.mjs`, 14.421 bytes). No sustituye a la salida de ejecución. |
| Registro de actividad del runner (`events.log`) | **PARCIAL** | Copiado; acredita actividad observada, no campaña certificada. |

## 4. Conclusión de la recuperación

Los artefactos originales **no son recuperables con la integridad exigida**: faltan la salida completa de ambas campañas de 8.490 tests y la salida íntegra del smoke. La fase 2 del plan queda justificada para generar un paquete de evidencia nuevo, trazable y hasheado en una campaña aparte (`validation_campaigns/auto-p0-cierre-2026-12-29/`), sin reescribir evidencias históricas.

## 5. Límites y gobernanza

- No se ha modificado código de aplicación, `.env`, tags, PR #132 ni campañas previas.
- `closureApplied=false`; Gate 0 PIT `BLOCKED`; Ruta B no autorizada; Ola 2 **NO AUTORIZADA**; `activationAllowed=false`; AUTO/PAPER **OFF**.
- Esta acta no certifica P0 ni el smoke: solo documenta el resultado de la búsqueda de artefactos originales.

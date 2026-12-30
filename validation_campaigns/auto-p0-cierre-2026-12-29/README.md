# Campaña `auto-p0-cierre-2026-12-29` — evidencia P0 (F-01) y smoke UI

- **Fecha:** 2026-12-29 (UTC)
- **Origen:** Fase 2 del plan de recuperación, tras el acta `validation_campaigns/auto-recuperacion-evidencia-p0-2026-12-29/dictamen.md`, que declaró **ausentes** las salidas completas originales de las dos ejecuciones de `pnpm test:py` (8.490 passed) y del smoke UI (`recoverySufficientForCertification=false`).
- **Árbol congelado:** `HEAD=442c6dabe5c6f0d9961d45f14e8174d88ac99dca`, rama `feat/adr-059-2-demo-empirica`; cambios locales rastreados sin variación durante la campaña. Diff canónico: `artifacts/tree-diff-442c6dab-dirty.patch`, `sha256=e481740e5e1dbcd1876faea6d4843aa5462df4b2432cd20879b4b22b122fbad8` (`git blob sha1=b97ccc5a4be09ce96e295c69d78d7bed9279b761`). El hash comunicado en la auditoría previa (`a4ca2556…`) procede de un pipe de texto de PowerShell; se conserva documentado en `artifacts/identity-canonical.json`.
- **Sin cambios de código de aplicación, `.env`, tags, campañas históricas ni PR #132.**
- **Gobernanza:** `activationAllowed=false`; AUTO/PAPER/LIVE OFF por defecto; Gate 0 PIT `BLOCKED` (`t0=2026-11-02`); Ruta B `NO AUTORIZADA`; Ola 2 `NO AUTORIZADA`; dinero virtual únicamente. Este paquete **no certifica** P0 ni cierra Ola 1 por sí mismo (`p0Certified=false`; la adhesión de cierre se decide en `auto-wave1-cierre-2026-12-29/` con verificador independiente).

---

## 1. Ficha P0 — aislamiento PostgreSQL F-01 y doble ejecución completa

| Campo | Evidencia |
| --- | --- |
| Requisito | F-01: la suite Python no debe operar sobre la base de desarrollo `bolsa_v1`; cada ejecución usa base efímera, migra, ejecuta y limpia. |
| Comando | `pnpm test:py` (dos ejecuciones consecutivas) mediante `run-two-full-suites.ps1`; runner `scripts/run-python-tests-isolated.mjs`. |
| Identidad | `artifacts/identity-before.json` y `artifacts/identity-after.json`: `head` idéntico `442c6dab…`; `dirtyDiffHash` de pipe idéntico `66bf849829063c106bddca15873f2a29b31729fc`; diff canónico SHA-256 `e481740e…`. `statusEntries` aumenta por artefactos nuevos sin rastrear de la propia campaña, no por cambios rastreados. |
| Run 1 | Inicio `2026-12-29T12:23:40.135Z`, fin `12:38:23.256Z`, duración `883.11 s`, exit `0`. Log: `logs/test-py-run1.out.log`. `8490 passed, 14 skipped, 230 warnings in 868.13s`. `Base efímera eliminada: bolsa_v1_test_my8ogknf_1f0d6c`. Conexiones `pg_stat_activity`: base efímera 0/0 (máx. 14), `bolsa_v1 máximo observado=0`. |
| Run 2 | Inicio `2026-12-29T12:38:23.267Z`, fin `12:53:05.483Z`, duración `882.21 s`, exit `0`. Log: `logs/test-py-run2.out.log`. `8490 passed, 14 skipped, 230 warnings in 868.77s`. `Base efímera eliminada: bolsa_v1_test_my8ozg6o_6429e1`. Conexiones: base efímera 0/0 (máx. 13), `bolsa_v1 máximo observado=0`. |
| Persistencia y limpieza | Logs íntegros de stdout/stderr persistidos; `artifacts/post-run-residual-databases.json` (`residualCount=0`, sin bases `bolsa_v1_test%`); `logs/agent-events-during-full-runs.log` copiado; `logs/test-py-runs-meta.json`. |
| Prueba adversaria | `apps/api-python/tests/test_pg_isolation_guard.py` (incluida en la suite completa y en re-baseline focalizado): rechaza `bolsa_v1` y bases no declaradas sin flag/CI, acepta prefijos `bolsa_v1_test_*`/`bolsa_v1_audit*`/`bolsa_v1_iso*`, flag explícito o CI, y modo offline sin `DATABASE_URL`. |
| Reservas conocidas (no ocultas) | 1) La guarda acepta explícitamente `BOLSA_TEST_DB_ISOLATED=1` y `CI=true`/`GITHUB_ACTIONS=true` aunque el nombre de base sea `bolsa_v1`; el runner fija ese flag pero apunta `DATABASE_URL` a la base efímera, por lo que la evidencia de no contaminación descansa en el runner y en el muestreo de `pg_stat_activity`, no en la guarda sola. 2) El monitor de `pg_stat_activity` es un muestreo periódico no vinculante (cada ~15 s) con resumen de máximos; no intercepta conexiones entre muestras. 3) La limpieza usa `finally` (`DROP DATABASE`), no garantizada ante terminación abrupta del proceso (SIGKILL/caída de energía); en esta campaña `post-run-residual-databases.json` confirma 0 residuos. |
| Veredicto técnico | **PASS técnico de evidencia P0** en el árbol declarado. `p0Certified=false` (la certificación/aceptación es acto separado; no se autopromociona). |

## 2. Ficha Smoke UI

| Campo | Evidencia |
| --- | --- |
| Comando | `node validation_campaigns/auto-p0-cierre-2026-12-29/smoke-ui-evidence.mjs` (script persistido; `PLAYWRIGHT_BROWSERS_PATH=%LOCALAPPDATA%\ms-playwright` para el navegador instalado). |
| Entorno aislado | API `http://127.0.0.1:8011` y Vite `http://127.0.0.1:5181`; base scratch `bolsa_v1_smoke_my8pk03c_2cafe7` creada, migrada con Alembic head, sembrada y eliminada en `finally`; `bolsa_v1_connections=0` al inicio y al fin; workers AUTO/PAPER/DÍA-D desactivados por env (`DIA_D_SIM_RUN_WORKER_ENABLED=false`, `PAPER_D_EXECUTE=0`, `AUTO_RUNTIME_WORKER_ENABLED=false`); `XTB_BRIDGE_AUTOSTART=0`. |
| Ventana | Inicio `2026-12-29T12:54:22.583Z`, fin `12:55:11.395Z`, `48.8 s`, exit `0`, `ok=true`. |
| Rutas | 7/7 con HTTP 200 y contenido renderizado: `/mesa` (833), `/trading` (1123), `/auto` (1443), `/auto/simular-valor` (1139), `/auto-monitor` (720), `/confirm` (1107), `/decision-journal` (798). Texto íntegro en `artifacts/smoke/routes/*.txt`, capturas en `artifacts/smoke/screenshots/*.png`. |
| Ayuda | 17/17 secciones abiertas y coincidentes con su encabezado (`helpSections[].matches=true`); etiquetas desde `help-registry.ts`. |
| `/api/health` | HTTP 200, `status=ok`, `database.status=ok`; `auto_runtime.worker_enabled=false`, `dia_d_sim_worker.details.workerEnabled=false`, `activationAllowed=false`. |
| Errores | `consoleErrors=[]`; `unexpectedFailedResponses=[]` (solo se excluye el 401 documentado de `/api/lifecycle/integrity` sin JWT). |
| Limpieza | `artifacts/smoke/post-smoke-residual-databases.json`: `residualCount=0` (sin `bolsa_v1_smoke%`, `bolsa_v1_test%` ni `bolsa_v1_audit_rebase%`). |
| Intento fallido preservado | `artifacts/smoke-attempt1-playwright-missing/`: primer arranque abortó antes de navegar porque el sandbox apuntaba `PLAYWRIGHT_BROWSERS_PATH` a una caché sin binario; se corrigió el entorno y se repitió limpio. No se oculta el intento. |
| Veredicto técnico | **PASS técnico del smoke UI** en el árbol declarado. |

---

## 3. Archivos y verificación

- `logs/`: salidas completas de las dos suites, stderr, metadatos y copia de eventos del agente durante las ejecuciones.
- `artifacts/`: identidad, diff canónico, comprobación de residuos, script de smoke, resultados JSON, textos y capturas.
- `checks/REQ-P0-F01-ISOLATION.json` y `checks/REQ-SMOKE-UI.json`: fichas estructuradas.
- `manifest.json`: manifiesto de campaña.
- `hashes.sha256`: SHA-256 de todos los archivos de la campaña (excepto el propio archivo), en formato `sha256sum`.

Verificación automática e independiente: `validation_campaigns/auto-wave1-cierre-2026-12-29/verify_evidence.py` (comprueba hashes, resultados, invariantes y decisiones de cierre) y `validation_campaigns/auto-wave1-cierre-2026-12-29/verificacion-independiente.md`.

# Audit pack — dictamen externo sobre la remediación `a51bff10`

- **Fecha:** 2026-12-18
- **Repo:** [`jvelasca/Bolsa_V1`](https://github.com/jvelasca/Bolsa_V1) (público) · **Rama:** `feat/dia-d-por-valor-simulador` (**no** `main`)
- **Commit sujeto:** `a51bff109b1502afcaa8cda51a703de273d90e14` (`a51bff10`), con padre `d89cfe875c79f2e55e00a780d74840ddde36dfeb` (`d89cfe87`).
- **Campaña de registro:** [validation_campaigns/auto-wave1-remediacion-a51bff10-2026-12-18/](../../validation_campaigns/auto-wave1-remediacion-a51bff10-2026-12-18/dictamen.md)
- **Naturaleza:** documento de registro y enlace para revisión de solo lectura. **No es un dictamen independiente**, no reproduce los resultados comunicados, no cierra requisitos, no modifica la matriz maestra ni la gobernanza.
- **Estado:** dictamen externo recibido calificado como **PASS técnico local** de la tanda sobre `a51bff10`; no elevado a certificación de CI, release ni autorización operativa. Gobernanza sin cambios: Gate 0 PIT histórico `BLOCKED`, PR #132 sin cambios, AUTO/PAPER no autorizado, dinero real no autorizado.
- **Referencia técnica del commit:** [docs/engineering/remediacion-limitaciones-pendientes-2026-12-18.md](remediacion-limitaciones-pendientes-2026-12-18.md).

---

## 1. Identidad inmutable y alcance del diff

| Elemento | Valor |
| --- | --- |
| Repositorio | `jvelasca/Bolsa_V1` (público) |
| Rama | `feat/dia-d-por-valor-simulador` |
| Commit sujeto | `a51bff109b1502afcaa8cda51a703de273d90e14` |
| Commit padre | `d89cfe875c79f2e55e00a780d74840ddde36dfeb` |
| Fecha del commit | `2026-12-18T16:16:51+01:00` |
| Mensaje | `cierre: remediación Docker, ESLint, E2E y calendarios A-07` |
| Versión monorepo | `2.11.249-beta` (sin bump en este commit) |
| Diff (`d89cfe87..a51bff10`) | **55 ficheros, +2241 / -192** |

Grupos principales del diff:

- **Verificación Python en Docker Linux:** `scripts/py-check-docker.mjs` y scripts `imports:py:docker` / `test:py:vectorbt:docker` en `package.json`.
- **Limpieza ESLint (`react-hooks/exhaustive-deps`):** hooks y controladores en `apps/web/src/features/backtests`, `charts`, `decision-journal`, `mesa`, `operations` y contextos asociados, sin relajar reglas.
- **E2E mock:** `apps/web/e2e/helpers/cabin-cert.ts` y specs `gp-e2e-v25`, `v26`, `v28`, `v29`, sustituyendo omisiones por aserciones reales y actualizando snapshots `win32`.
- **Calendarios A-07:** `packages/py/market/src/bolsa_market/market_calendar.py`, `list_freshness.py`, 8 manifiestos en `config/market-calendars/` (`bme`, `xetra`, `euronext_paris`, `borsa_italiana`, `euronext_amsterdam`, `euronext_brussels`, `nasdaq_helsinki`, `us`) y `scripts/generate_market_calendar_manifests.py`.
- **Propagación de venue/frescura:** repositorios, scans, contexto operacional, `get_instrument_data_status.py`, `dia_d_sim_run_worker.py` y tests asociados.
- **Documentación:** `CHANGELOG.md`, `docs/engineering/degradacion-frescura-listas-estudio-2026-12-18.md`, `docs/engineering/remediacion-limitaciones-pendientes-2026-12-18.md`.

---

## 2. Resultados comunicados por el dictamen

Los siguientes resultados son los **comunicados por el dictamen externo recibido** sobre `a51bff10`; esta campaña no los ha re-ejecutado ni auditado sus diffs. Se transcriben en [checks/REQ-REMEDIACION-A51BFF10.json](../../validation_campaigns/auto-wave1-remediacion-a51bff10-2026-12-18/checks/REQ-REMEDIACION-A51BFF10.json) con `comunicado: true` y `reproducidoEnEstaCampana: false`.

| Área | Resultado comunicado |
| --- | --- |
| Python en Docker Linux | 8.404 passed, 15 skipped, 0 failed |
| import-linter | 4 contratos conservados, 0 rotos |
| vectorbt_optuna | 4 passed |
| Ruff / mypy | Sin incidencias; 666 ficheros revisados |
| Frontend | Typecheck OK; 423 archivos Vitest, 3.165 tests |
| ESLint | 0 errores, 0 warnings |
| E2E mock | 44 passed, 13 skipped (Estudios omitido por diseño) |
| Calendarios A-07 | 8 manifiestos, digests y calendarios comprobados |
| Smoke estricto | Endpoints y UI responden con frescura basada en manifiestos (`MARKET_CALENDAR_ALLOW_LEGACY=false`) |

Mejoras reconocidas por el dictamen respecto al cierre anterior:

1. Entorno Python reproducible en Linux: desaparece la limitación local de Windows que impedía validar `vectorbt` e `import-linter`.
2. Calidad frontend: se eliminan los 24 warnings previos sin ocultarlos mediante relajación de reglas.
3. E2E: las pruebas de AUTO pasan de comprobar aperturas superficiales a validar aserciones reales.
4. A-07: calendarios por venue real y resolución fail-closed ante ambigüedades; el smoke no depende del fallback legacy.
5. Frescura: los estados `current`, `stale` y `empty` quedan diferenciados en los resultados comunicados.

---

## 3. CI remoto observado

> Sección añadida por esta campaña de registro; **no forma parte** del dictamen externo.

Consultado con `gh run list --commit a51bff109b1502afcaa8cda51a703de273d90e14`, los cuatro workflows disparados por el push de `a51bff10` figuran `completed` / `success`:

| Workflow | Run | Estado |
| --- | --- | --- |
| Python CI | [50324670154](https://github.com/jvelasca/Bolsa_V1/actions/runs/50324670154) | success |
| Frontend CI | [50324670379](https://github.com/jvelasca/Bolsa_V1/actions/runs/50324670379) | success |
| Fase 2 scientific | [50324670215](https://github.com/jvelasca/Bolsa_V1/actions/runs/50324670215) | success |
| Optimize lab | [50324670444](https://github.com/jvelasca/Bolsa_V1/actions/runs/50324670444) | success |

Esta observación se limita al estado agregado de los workflows; no implica inspección de logs, diffs ni de los jobs individuales.

---

## 4. Límites y salvaguardas

- **Resultados locales no reproducidos aquí:** el dictamen los califica como locales, ejecutados en Docker Linux; no equivalen a certificación de CI remoto ni de release. Esta campaña no ha generado `logs/` ni artefactos de ejecución propios.
- **Estudios:** los 13 E2E omitidos corresponden a Estudios y no deben contarse como PASS. La pestaña sigue oculta y los tests omitidos por diseño mientras no exista contrato backend `GET/POST /api/auto/estudios`.
- **Calendarios A-07:** manifiestos generados con `exchange-calendars==4.13.4` pinneado, no descargados de webs de cada exchange. Cobertura provisionada 2024-01-01…2027-12-31; fuera de rango y venues no mapeados fallan cerrados. `UNKNOWN` puede degradar a frescura `unknown` en visualización.
- **Bloqueos de host Windows:** `grimp._rustgrimp` (`import-linter`) y `llvmlite.dll` (`vectorbt`/`numba`) siguen bloqueados en el host; se validan vía contenedor Linux con `scripts/py-check-docker.mjs`.
- **Gobernanza sin cambios:** Gate 0 PIT histórico `BLOCKED`; matriz maestra sin modificar; PR #132 no aprobada ni modificada; Ruta B no autorizada; AUTO/PAPER no autorizado; workers `OFF`; dinero real no autorizado. Se mantiene la separación entre simulación DÍA-D y ejecución AUTO/PAPER.
- **Contraste independiente:** esta campaña no ha inspeccionado los diffs de `a51bff10` ni contrastado el commit en GitHub; solo registra el dictamen recibido y la observación de estado de CI indicada arriba.

---

## 5. Límites abiertos y siguiente alcance

No se implementa nada en este acto; esta sección deja el mapa de trabajo futuro y sus condiciones de desbloqueo.

| Límite abierto | Tipo | Condición de desbloqueo / siguiente alcance |
| --- | --- | --- |
| CI remoto no certificado en el dictamen | Evidencia | Cubierto por la observación agregada de §3 para `a51bff10`; mantener evidencia. No requiere acción de código. |
| E2E de Estudios (13 skipped) | Técnico | Requiere contrato backend `GET/POST /api/auto/estudios` (runs, `cancel`/`resume`, auth/aislamiento por owner, persistencia y contrato OpenAPI/`schema.d.ts` regenerado). Trabajo futuro separado con su propio plan y aprobación: backend, des-ocultar la pestaña en `ANALISIS_TABS` y retirar el `.skip` de `apps/web/e2e/gp-e2e-ui-estudios-mock.spec.ts`. |
| AUTO/PAPER y dinero real | Gobernanza | Bloqueo no técnico; sigue **NO AUTORIZADO** mientras Gate 0 PIT histórico permanezca `BLOCKED` y PR #132 no esté aprobada. |
| DLL bloqueadas en el host Windows | Entorno | Mitigado con `scripts/py-check-docker.mjs` y los scripts `imports:py:docker` / `test:py:vectorbt:docker`; no se cambia la política del host. |
| Procedencia de calendarios A-07 | Evidencia / datos | Manifiestos generados con tooling pinneado; una verificación cruzada externa por exchange queda fuera de alcance. |
| Contraste independiente del diff de `a51bff10` | Auditoría | Este acto solo registra evidencia; no constituye revisión de código independiente. |

---

## 6. Referencias

- [validation_campaigns/auto-wave1-remediacion-a51bff10-2026-12-18/dictamen.md](../../validation_campaigns/auto-wave1-remediacion-a51bff10-2026-12-18/dictamen.md)
- [validation_campaigns/auto-wave1-remediacion-a51bff10-2026-12-18/checks/REQ-REMEDIACION-A51BFF10.json](../../validation_campaigns/auto-wave1-remediacion-a51bff10-2026-12-18/checks/REQ-REMEDIACION-A51BFF10.json)
- [validation_campaigns/auto-wave1-remediacion-a51bff10-2026-12-18/hashes.sha256](../../validation_campaigns/auto-wave1-remediacion-a51bff10-2026-12-18/hashes.sha256)
- [docs/engineering/remediacion-limitaciones-pendientes-2026-12-18.md](remediacion-limitaciones-pendientes-2026-12-18.md)
- [docs/engineering/degradacion-frescura-listas-estudio-2026-12-18.md](degradacion-frescura-listas-estudio-2026-12-18.md)

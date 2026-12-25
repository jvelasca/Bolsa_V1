# Revalidación en el árbol del sello — `v2.88.254-beta` — 2026-12-25

Comandos ejecutados localmente antes de crear el commit y el tag
`v2.88.254-beta`, sobre el árbol de trabajo del sello. No sustituye el
Release tag CI.

## Resultados

| Comprobación | Comando | Resultado |
| --- | --- | --- |
| Contrato API ficha | `.\.venv\Scripts\python.exe -m pytest apps/api-python/tests/test_instrument_technical_analysis_route.py -q` | **5 passed in 1.40s** (exit 0) |
| Regresiones tarjeta + operativa | `pnpm --filter @bolsa/web exec vitest run src/features/trading/technical-analysis-card.test.tsx src/features/trading/operativa-analisis-diario.test.tsx` | **2 archivos / 8 passed** (tarjeta **4 passed**) |
| Timeout bajo carga | 4 procesos de carga CPU + 5 repeticiones de `dia-d-auto-run.test.tsx` | **5/5 sin fallos** (2.13 / 1.98 / 2.03 / 1.97 / 1.99 s) |
| Aislamiento Python | 10 repeticiones de `test_index_membership_join_leave.py -q` | **10/10 sin fallos**; **2 passed in 0.60s** |
| Ruff | `.\.venv\Scripts\python.exe -m ruff check packages/py apps/api-python --config pyproject.toml` | **All checks passed** (exit 0) |
| Import-linter | `.\.venv\Scripts\lint-imports.exe --config packages/py/.importlinter` | **4 contracts kept, 0 broken** (790 ficheros, 4677 dependencias) |
| Mypy | `.\.venv\Scripts\python.exe -m mypy packages/py/domain/src packages/py/market/src packages/py/infrastructure/src packages/py/application/src apps/api-python/src --follow-imports=silent` | **Success: no issues found in 679 source files** |
| Pytest aplicación + guardias | `.\.venv\Scripts\python.exe -m pytest packages/py/application/tests apps/api-python/tests/test_dia_d_bump_guard.py apps/api-python/tests/test_instrument_technical_analysis_route.py packages/py/analytics/tests/test_analysis_card_v1.py packages/py/analytics/tests/test_analysis_scorecard_v1.py -q` | **4121 passed in 228.22s** (exit 0) |
| Web typecheck | `pnpm --filter @bolsa/web typecheck` | exit 0 |
| Web lint | `pnpm --filter @bolsa/web lint` | exit 0 |
| Web suite completa | `pnpm --filter @bolsa/web test` | **428 archivos / 3244 tests passed** (46.56s) |
| Contrato web | `pnpm --filter @bolsa/web contract:check` | **OK** — `openapi.json` y `schema.d.ts` coinciden |
| Build web | `pnpm --filter @bolsa/web build` | **OK** — `vite build` 2759 módulos, 5.42s |
| Playwright mock S5 | `E2E_RUN=1`, `PLAYWRIGHT_BROWSERS_PATH=%LOCALAPPDATA%\ms-playwright`, `playwright test e2e/gp-s5-rediseno-s1-s4.spec.ts --workers=1` | **11 passed** (48.5s) |
| Playwright mock acceso DÍA-D | mismo entorno, `e2e/gp-e2e-mercado-dia-d-access-feedback-mock.spec.ts --workers=1` | **4 passed** (20.7s) |
| Manifiesto SHA-256 | [`02-cierre-hashes.sha256.txt`](./02-cierre-hashes.sha256.txt) contra el árbol del sello | **0 discrepancias** |
| PNG excluidos | `git status --porcelain -- docs/engineering/evidence/mercado-dia-d-2026-12-21 docs/engineering/evidence/s5-rediseno-2026-11-12` | sin cambios (restaurados tras Playwright) |
| Borrador excluido | `git status --porcelain -uall` | `bbva-comentario-auditoria-externa-2026-12-21.md` (`??`, fuera del commit) |

## Detalle de las correcciones

- **Contrato API.** `GET /api/instruments/{id}/technical-analysis` devuelve
  `{"data": { ... }}` con `publication` como objeto dict (también en
  `unmeasured`, que trae `publication.gaps`). Nunca devuelve `{"data": []}`.
  El test fija además `404` para instrumento inexistente y `422` para
  timeframe inválido.
- **Tarjeta.** `TechnicalAnalysisPayload.publication` pasa a opcional/null y se
  valida en runtime que `data` es objeto no-array con `status` string. Estados
  propios: `technical-analysis-no-publication` (ficha sin publicación),
  `technical-analysis-empty` (respuesta vacía o malformada) y
  `technical-analysis-error` (error de API). La tarjeta con publicación
  conserva `technical-analysis-card`.
- **Mock E2E.** `technicalAnalysisMock` devuelve `status: "unmeasured"`,
  `publication` con `gaps` y `measured: false`, sin dirección ni señal
  inventada. La rama se evalúa antes del fallback genérico `{ data: [] }`.
- **Timeout.** El fallo de `.253` era el timeout por defecto de Vitest
  (5000 ms) cortando el test antes que sus propios `waitFor` con `SLOW_CI`
  (10 000 ms); no había timers ni promesa colgada. Se declara
  `TEST_TIMEOUT = 15_000` por test en los tests que usan `SLOW_CI`, sin subir
  el global.
- **Red en Python.** El provider por defecto resolvía SPX descargando
  constitutivos por red; un fallo dejaba solo IBEX35 y producía `assert 1 == 2`.
  El stub determina IBEX35/SPX listos y el resto `None` sin E/S.

## Nota de ejecución

No se arrancó la API, workers, lanzador ni servicios vivos; no se aplicaron
migraciones sobre `bolsa_v1`; no se ejecutó ninguna operación sobre cuentas o
modos AUTO/PAPER/LIVE. El tag `v2.88.253-beta` no se movió ni se reetiquetó.

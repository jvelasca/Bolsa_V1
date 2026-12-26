# Revalidación en el árbol del sello — `v2.88.255-beta` — 2026-12-26

Comandos ejecutados localmente antes de crear el commit y el tag
`v2.88.255-beta`, sobre el árbol de trabajo del sello. No sustituye el
Release tag CI.

## Resultados

| Comprobación | Comando | Resultado |
| --- | --- | --- |
| Ruff | `.\.venv\Scripts\python.exe -m ruff check packages/py apps/api-python --config pyproject.toml` | **All checks passed** (exit 0) |
| Import-linter | `.\.venv\Scripts\lint-imports.exe --config packages/py/.importlinter` | **4 contracts kept, 0 broken** (793 ficheros, 4699 dependencias) |
| Mypy | `.\.venv\Scripts\python.exe -m mypy packages/py/domain/src packages/py/market/src packages/py/infrastructure/src packages/py/application/src apps/api-python/src --follow-imports=silent` | **Success: no issues found in 680 source files** |
| Pytest aplicación + guardias | `.\.venv\Scripts\python.exe -m pytest packages/py/application/tests apps/api-python/tests/test_dia_d_bump_guard.py packages/py/analytics/tests/test_analysis_pack_v3_contract.py packages/py/analytics/tests/test_analysis_card_v1.py packages/py/analytics/tests/test_analysis_scorecard_v1.py -q` | **4146 passed, 2 skipped, 3 errors in 283.36s** (exit 1) |
| Pytest focalizado del sello | `.\.venv\Scripts\python.exe -m pytest apps/api-python/tests/test_dia_d_bump_guard.py packages/py/analytics/tests/test_analysis_pack_v3_contract.py packages/py/analytics/tests/test_analysis_pack_v2_golden.py packages/py/application/tests/test_fundamental_pit_contract_v1.py packages/py/analytics/tests/test_analysis_card_v1.py packages/py/analytics/tests/test_analysis_scorecard_v1.py -q` | **107 passed in 12.17s** (exit 0) |
| Web typecheck | `pnpm --filter @bolsa/web typecheck` | exit 0 |
| Web lint | `pnpm --filter @bolsa/web lint` | exit 0 |
| Web suite completa | `pnpm --filter @bolsa/web test` | **428 archivos / 3244 tests passed** (47.92s, exit 0) |
| Contrato web | `pnpm --filter @bolsa/web contract:check` | **OK** — `openapi.json` y `schema.d.ts` coinciden |
| Build web | `pnpm --filter @bolsa/web build` | **OK** — `vite build` 6.11s (exit 0) |
| Ventana / CI helpers | `pnpm window:test` | **86 pass / 0 fail** (exit 0) |
| Hashes históricos | `.\.venv\Scripts\python.exe docs/engineering/evidence/reauditoria-premisas-2026-12-25/verify_historicos_hashes.py` | **7 MATCH / `differences=0`** (exit 0) |
| Manifiesto SHA-256 | [`02-cierre-hashes.sha256.txt`](./02-cierre-hashes.sha256.txt) contra el árbol del sello | **0 discrepancias** |

## Nota sobre los 3 errores de la batería completa

Los 3 `ERROR at setup` de la batería completa corresponden a
`packages/py/application/tests/test_instrument_lifecycle_db.py`
(`test_purge_with_sync_logs_does_not_nullify`,
`test_remove_without_purge_keeps_instrument`,
`test_delete_blocked_while_still_in_list`): el fixture intenta crear un engine
PostgreSQL y `psycopg` falla con `ImportError: no pq wrapper available` (DLL de
`psycopg_binary` bloqueada por Application Control de Windows y sin `libpq`
local). Es una limitación del entorno local sin PostgreSQL operativo; el CI de
tag ejecuta la batería con PostgreSQL. Ningún test del sello falla: la batería
focalizada (guardia de bump DÍA-D, pack v3 + goldens v2, contrato
`fundamental_pit_v1`, ficha y scorecard) da **107 passed**.

## Comandos de validación reproducibles

```powershell
.\.venv\Scripts\python.exe -m ruff check packages/py apps/api-python --config pyproject.toml
.\.venv\Scripts\lint-imports.exe --config packages/py/.importlinter
.\.venv\Scripts\python.exe -m mypy packages/py/domain/src packages/py/market/src packages/py/infrastructure/src packages/py/application/src apps/api-python/src --follow-imports=silent
.\.venv\Scripts\python.exe -m pytest packages/py/application/tests apps/api-python/tests/test_dia_d_bump_guard.py packages/py/analytics/tests/test_analysis_pack_v3_contract.py packages/py/analytics/tests/test_analysis_card_v1.py packages/py/analytics/tests/test_analysis_scorecard_v1.py -q
pnpm --filter @bolsa/web typecheck
pnpm --filter @bolsa/web lint
pnpm --filter @bolsa/web test
pnpm --filter @bolsa/web contract:check
pnpm --filter @bolsa/web build
pnpm window:test
.\.venv\Scripts\python.exe docs/engineering/evidence/reauditoria-premisas-2026-12-25/verify_historicos_hashes.py
```

## Nota de ejecución

No se arrancó la API, workers, lanzador ni servicios vivos; no se aplicaron
migraciones sobre `bolsa_v1`; no se ejecutó ninguna operación sobre cuentas o
modos AUTO/PAPER/LIVE. Los tags previos (`v2.88.254-beta` y anteriores) no se
movieron ni se reetiquetaron.

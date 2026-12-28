# Validación local del sello — `v2.88.257-beta` — 2026-12-28

Comandos ejecutados localmente antes de crear el commit y el tag
`v2.88.257-beta`, sobre el árbol de trabajo del sello. No sustituye el Release
tag CI.

## Resultados

| Comprobación | Comando | Resultado |
| --- | --- | --- |
| Ruff completo | `.\.venv\Scripts\python.exe -m ruff check packages/py apps/api-python --config pyproject.toml` | **All checks passed!** (exit 0) |
| Import-linter | `.\.venv\Scripts\lint-imports.exe --config packages/py/.importlinter` | **4 contracts kept, 0 broken** (802 ficheros, 4773 dependencias) |
| Mypy (objetivo del CI) | `.\.venv\Scripts\python.exe -m mypy packages/py/domain/src packages/py/market/src packages/py/infrastructure/src packages/py/application/src apps/api-python/src --follow-imports=silent` | **Success: no issues found in 682 source files** (exit 0) |
| Mypy (servicio corregido) | `.\.venv\Scripts\python.exe -m mypy packages/py/application/src/bolsa_application/technical_analysis_service.py --config-file pyproject.toml` | **Success: no issues found in 1 source file** (exit 0) |
| Verificador read-only | `.\.venv\Scripts\python.exe tools\adr059_2_reaudit.py` | **7 PASS / 0 PARTIAL / 0 FAIL** (exit 0) |
| Regresión ADR-058 + ADR-059.2 | `.\.venv\Scripts\python.exe -m pytest packages/py/application/tests/test_technical_analysis_profile_versions.py packages/py/application/tests/test_technical_analysis_promotion_and_fundamental.py packages/py/analytics/tests/test_analysis_card_v1.py packages/py/analytics/tests/test_analysis_scorecard_v1.py packages/py/analytics/tests/test_analysis_measurement_frozen_v1.py packages/py/analytics/tests/test_analysis_learning_feed_v1.py packages/py/analytics/tests/test_analysis_improvement_v1.py -q` | **71 passed** (exit 0) |
| Guardia de bump DÍA-D | `.\.venv\Scripts\python.exe -m pytest apps/api-python/tests/test_dia_d_bump_guard.py -q` | **3 passed** (2 warnings de limpieza de residuos sin PostgreSQL local) |
| Contrato web | `pnpm --filter @bolsa/web contract:check` | **OK** — `openapi.json` y `schema.d.ts` coinciden con el commit (exit 0) |
| Ventana / helpers | `pnpm window:test` | **86 pass / 0 fail** (exit 0) |
| Espacios en blanco | `git diff --check` | sin observaciones de contenido (exit 0) |
| Manifiesto SHA-256 | [`02-cierre-hashes.sha256.txt`](./02-cierre-hashes.sha256.txt) verificado con SHA-256 contra el árbol del sello | **0 discrepancias** |

## Notas de ejecución

- Los `warnings` de pytest provienen de `conftest.py`: la limpieza de residuos
  se omite porque la base PostgreSQL local no responde. No es un fallo de las
  pruebas del sello.
- **Mypy:** en este ciclo el objetivo completo del CI ejecutó en local sobre
  Windows y terminó sin errores (**682 ficheros**), reproduciendo el número de
  ficheros del job `python` del Release tag CI.
- La regresión cubre explícitamente `threshold_held`, `threshold_pierced`,
  `invalidated` e `inconclusive`, además de la invalidación direccional
  alcista/bajista, misma vela/hora y huecos semanales.
- **PostgreSQL real:** los bloques completos de `lifecycle-pg` (agrupaciones,
  Golden Day 2.0, AUTO, universo/DÍA-D, Crash/Recovery, multiproceso) quedan
  como autoridad del Release tag CI; no se ejecutaron en local. La actualización
  de las guardias de head no debilita los roundtrip ni las aserciones.
- No se arrancó la API, workers, lanzador ni servicios vivos; no se aplicaron
  migraciones sobre `bolsa_v1`; no se ejecutó ninguna operación sobre cuentas o
  modos AUTO/PAPER/LIVE. Los tags previos y `main` no se movieron.

## Comandos reproducibles

```powershell
.\.venv\Scripts\python.exe -m ruff check packages/py apps/api-python --config pyproject.toml
.\.venv\Scripts\lint-imports.exe --config packages/py/.importlinter
.\.venv\Scripts\python.exe -m mypy packages/py/domain/src packages/py/market/src packages/py/infrastructure/src packages/py/application/src apps/api-python/src --follow-imports=silent
.\.venv\Scripts\python.exe tools\adr059_2_reaudit.py
.\.venv\Scripts\python.exe -m pytest packages/py/application/tests/test_technical_analysis_profile_versions.py packages/py/application/tests/test_technical_analysis_promotion_and_fundamental.py packages/py/analytics/tests/test_analysis_card_v1.py packages/py/analytics/tests/test_analysis_scorecard_v1.py packages/py/analytics/tests/test_analysis_measurement_frozen_v1.py packages/py/analytics/tests/test_analysis_learning_feed_v1.py packages/py/analytics/tests/test_analysis_improvement_v1.py -q
.\.venv\Scripts\python.exe -m pytest apps/api-python/tests/test_dia_d_bump_guard.py -q
pnpm --filter @bolsa/web contract:check
pnpm window:test
git diff --check
sha256sum -c docs/engineering/evidence/v2.88.257/02-cierre-hashes.sha256.txt
```

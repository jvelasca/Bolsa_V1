# Validación local del sello — `v2.88.258-beta` — 2026-12-28

Comandos ejecutados localmente antes de crear el commit y el tag
`v2.88.258-beta`. No sustituye el Release tag CI.

## Resultados

| Comprobación | Comando | Resultado |
| --- | --- | --- |
| Ruff completo | `.\.venv\Scripts\python.exe -m ruff check packages/py apps/api-python --config pyproject.toml` | **All checks passed!** (exit 0) |
| Import-linter | `.\.venv\Scripts\lint-imports.exe --config packages/py/.importlinter` | **4 contracts kept, 0 broken** (802 ficheros, 4773 dependencias) |
| Mypy (objetivo del CI) | `.\.venv\Scripts\python.exe -m mypy packages/py/domain/src packages/py/market/src packages/py/infrastructure/src packages/py/application/src apps/api-python/src --follow-imports=silent` | **Success: no issues found in 682 source files** (exit 0) |
| Verificador read-only | `.\.venv\Scripts\python.exe tools\adr059_2_reaudit.py` | **7 PASS / 0 PARTIAL / 0 FAIL** (exit 0) |
| Regresión ADR-058 + ADR-059.2 | `.\.venv\Scripts\python.exe -m pytest packages/py/application/tests/test_technical_analysis_profile_versions.py packages/py/application/tests/test_technical_analysis_promotion_and_fundamental.py packages/py/analytics/tests/test_analysis_card_v1.py packages/py/analytics/tests/test_analysis_scorecard_v1.py packages/py/analytics/tests/test_analysis_measurement_frozen_v1.py packages/py/analytics/tests/test_analysis_learning_feed_v1.py packages/py/analytics/tests/test_analysis_improvement_v1.py -q` | **71 passed** (exit 0) |
| Guardia de bump DÍA-D | `.\.venv\Scripts\python.exe -m pytest apps/api-python/tests/test_dia_d_bump_guard.py -q` | **3 passed** (2 warnings de limpieza de residuos sin PostgreSQL local) |
| Contrato web | `pnpm --filter @bolsa/web contract:check` | **OK** (exit 0) |
| Ventana / helpers | `pnpm window:test` | **86 pass / 0 fail** (exit 0) |
| Manifiesto SHA-256 | [`02-cierre-hashes.sha256.txt`](./02-cierre-hashes.sha256.txt) verificado contra un checkout del árbol del tag `v2.88.258-beta` | **0 discrepancias** |

## Notas de ejecución

- Los `warnings` de pytest provienen de `conftest.py` (sin PostgreSQL local).
- El Release tag CI de `.257` (run 52303223136 attempt 2) ya acreditó Mypy
  **682 ficheros**, lifecycle-pg, Golden Day 2.0, AUTO ruta REAL, universo/DÍA-D,
  Crash/Recovery, Concurrent AUTO, HardKill recovery, crash injection matrix y
  multiproceso AUTO en verde antes de este sello; `.258` no cambia código
  funcional respecto a `.257`.
- El manifiesto se calcula sobre los **blobs versionados** (`git cat-file`),
  no sobre la copia local de trabajo, evitando la discrepancia CRLF/LF que
  afectó a `v2_103_reenvio_settlements_politica.py` en `.257`.
- No se arrancó la API, workers, lanzador ni servicios vivos; no se aplicaron
  migraciones sobre `bolsa_v1`; no se ejecutó ninguna operación AUTO/PAPER/LIVE.
  Los tags previos y `main` no se movieron.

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
sha256sum -c docs/engineering/evidence/v2.88.258/02-cierre-hashes.sha256.txt
```

# Validación local del sello — `v2.88.256-beta` — 2026-12-28

Comandos ejecutados localmente antes de crear el commit y el tag
`v2.88.256-beta`, sobre el árbol de trabajo del sello. No sustituye el Release
tag CI.

## Resultados

| Comprobación | Comando | Resultado |
| --- | --- | --- |
| Ruff completo | `.\.venv\Scripts\python.exe -m ruff check packages/py apps/api-python --config pyproject.toml` | **All checks passed!** (exit 0) |
| Import-linter | `.\.venv\Scripts\lint-imports.exe --config packages/py/.importlinter` | **4 contracts kept, 0 broken** (802 ficheros, 4773 dependencias) |
| Verificador read-only | `.\.venv\Scripts\python.exe tools\adr059_2_reaudit.py` | **7 PASS / 0 PARTIAL / 0 FAIL** (exit 0) |
| Pytest focalizado ADR-059.2 + guardia de bump | `.\.venv\Scripts\python.exe -m pytest tools/adr059_2_demo_empirical/tests apps/api-python/tests/test_dia_d_bump_guard.py -q` | **31 passed, 2 warnings in 10.95s** (exit 0) |
| Pytest ampliado de módulos afectados | `.\.venv\Scripts\python.exe -m pytest tools/adr059_2_demo_empirical/tests apps/api-python/tests/test_dia_d_bump_guard.py packages/py/analytics/tests/test_analysis_experiment_v1.py packages/py/analytics/tests/test_analysis_experimental_v1.py packages/py/application/tests/test_learning_research_service.py packages/py/application/tests/test_technical_analysis_profile_versions.py packages/py/application/tests/test_technical_analysis_promotion_and_fundamental.py apps/api-python/tests/test_instrument_technical_analysis_route.py -q` | **74 passed, 2 warnings in 16.95s** (exit 0) |
| Web typecheck | `pnpm --filter @bolsa/web typecheck` | exit 0 |
| Web lint | `pnpm --filter @bolsa/web lint` | exit 0 |
| Web suite completa | `pnpm --filter @bolsa/web test` | **428 archivos / 3247 tests passed** (45.12s, exit 0) |
| Contrato web | `pnpm --filter @bolsa/web contract:check` | **OK** — `openapi.json` y `schema.d.ts` coinciden con el commit (exit 0) |
| Build web | `pnpm --filter @bolsa/web build` | **OK** — `tsc -b && vite build`, 2759 módulos, 5.99s (exit 0) |
| Ventana / helpers | `pnpm window:test` | **86 pass / 0 fail** (exit 0) |
| Espacios en blanco | `git diff --check` | sin observaciones (exit 0) |
| Manifiesto SHA-256 | [`02-cierre-hashes.sha256.txt`](./02-cierre-hashes.sha256.txt) verificado con SHA-256 contra el árbol del sello | **0 discrepancias** |

## Notas de ejecución

- Los dos `warnings` de pytest provienen de `conftest.py`: la limpieza de
  residuos se omite porque la base PostgreSQL local no responde. No es un fallo
  de las pruebas del sello; las 31 y 74 pruebas focalizadas pasan.
- **Mypy:** la ejecución local quedó bloqueada por Application Control de
  Windows al cargar el binario/módulo (`mypy` y `python -m mypy` fallan con
  `DLL load failed while importing main`). No se declara ejecutado localmente;
  el job `python` del Release tag CI lo ejecuta en Linux.
- No se ejecutó la suite Python completa de aplicación en local; la validación
  local se centró en la batería focalizada ADR-059.2, la guardia de bump y los
  módulos afectados por el saneamiento Ruff.
- `contract:check` se ejecutó tras el commit de saneamiento y tras el commit del
  sello; en ambos casos regenera en sitio y confirma cero diferencias frente al
  árbol versionado.
- El verificador read-only se ejecutó de nuevo tras el saneamiento Ruff y el
  commit del sello: **7 PASS**. Sus siete checks no cambian; se amplió la lista
  de rutas autorizadas de la superficie congelada para el módulo de potencia
  read-only y para el saneamiento Ruff sin cambio de comportamiento de
  `experiment_v1.py` y su test.
- No se arrancó la API, workers, lanzador ni servicios vivos; no se aplicaron
  migraciones sobre `bolsa_v1`; no se ejecutó ninguna operación sobre cuentas o
  modos AUTO/PAPER/LIVE. Los tags previos y `main` no se movieron.

## Comandos reproducibles

```powershell
.\.venv\Scripts\python.exe -m ruff check packages/py apps/api-python --config pyproject.toml
.\.venv\Scripts\lint-imports.exe --config packages/py/.importlinter
.\.venv\Scripts\python.exe tools\adr059_2_reaudit.py
.\.venv\Scripts\python.exe -m pytest tools/adr059_2_demo_empirical/tests apps/api-python/tests/test_dia_d_bump_guard.py -q
pnpm --filter @bolsa/web typecheck
pnpm --filter @bolsa/web lint
pnpm --filter @bolsa/web test
pnpm --filter @bolsa/web contract:check
pnpm --filter @bolsa/web build
pnpm window:test
git diff --check
sha256sum -c docs/engineering/evidence/v2.88.256/02-cierre-hashes.sha256.txt
```

# Revalidación en el árbol del sello — `v2.88.253-beta` — 2026-12-24

Comandos ejecutados localmente antes de crear el commit y el tag
`v2.88.253-beta`, sobre el árbol de trabajo del sello. No sustituye el
Release tag CI.

## Resultados

| Comprobación | Comando | Resultado |
| --- | --- | --- |
| Focalizado ficha/medición/noticias | `.\.venv\Scripts\python.exe -m pytest ...` (10 ficheros de `packages/py/analytics/tests` y `packages/py/application/tests`) | **115 passed in 7.93s** (exit 0) |
| Sondas reproducibles | `.\.venv\Scripts\python.exe -B scripts\verify\verify_technical_analysis_measurement.py` | **5/5 `ok: true`** (exit 0) |
| Web typecheck | `pnpm --filter @bolsa/web typecheck` | exit 0 |
| Web lint | `pnpm --filter @bolsa/web lint` | exit 0 |
| Web tarjeta | `pnpm --filter @bolsa/web exec vitest run src/features/trading/operativa-analisis-diario.test.tsx` | **1 archivo / 4 passed** (exit 0) |
| Suite aplicación | `.\.venv\Scripts\python.exe -m pytest packages/py/application/tests -q` | **4071 passed, 5 skipped in 207.31s** (exit 0) |
| Hashes de cierre | `02-cierre-hashes.sha256.txt` contra el árbol | **0 discrepancias** |
| Higiene de diff | `git diff --check` sobre el diff versionado antes de staging | limpio (solo avisos CRLF/LF preexistentes); los dumps crudos de evidencia pueden conservar espacios finales literales |
| PNG excluidos | `git status --porcelain -- <12 PNG>` | sin cambios tras restaurar a `.252` |
| Borrador excluido | `git status --porcelain -uall` | única ruta excluida pendiente: `bbva-comentario-auditoria-externa-2026-12-21.md` (`??`, fuera del commit) |

## Sondas (`5/5 ok: true`)

- `daily_manifest_holiday`: `threshold_held`, `calendarSource=manifest`.
- `weekly_20_bars`: `threshold_held`, `calendarSource=weekday_fallback`.
- `weekly_missing_full_week`: `in_progress`, `calendarGap=["2024-W10"]`.
- `threshold_first_then_adverse`: `invalidated`, `barsObserved=2`.
- `threshold_first_single_bar_pierced`: `threshold_pierced`, `barsObserved=20`.

## Nota de ejecución

No se arrancó la API, workers, lanzador ni servicios vivos; no se aplicaron
migraciones sobre `bolsa_v1`; no se ejecutó ninguna operación sobre cuentas o
modos AUTO/PAPER/LIVE.

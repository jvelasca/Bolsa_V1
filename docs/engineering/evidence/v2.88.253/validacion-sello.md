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
| Hashes de cierre (estado de cierre `53fe1370`) | `02-cierre-hashes.sha256.txt` contra el árbol de cierre | **0 discrepancias** antes de los fixes CI; tras los fixes, `02-cierre-hashes.post-ci-fix.sha256.txt` contra el árbol sellado: **0 discrepancias** |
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

## Correcciones exigidas por el primer CI de rama (2026-12-24)

El primer push de la rama disparó CI en rojo en `Python CI`
([run 51545752119](https://github.com/jvelasca/Bolsa_V1/actions/runs/51545752119))
y `Frontend CI`
([run 51545752130](https://github.com/jvelasca/Bolsa_V1/actions/runs/51545752130)).
Causas y correcciones aplicadas en un commit posterior, sin force-push:

1. **Ruff `I001` (10 ficheros).** Orden de imports corregido con
   `ruff check packages/py apps/api-python --config pyproject.toml --fix`;
   `ruff check` posterior: **All checks passed**. Afectó a
   `technical_analysis_service.py` y a las migraciones `084`, `085`, `086`
   (incluidos en el manifiesto de cierre original), además de la ruta nueva, el
   embudo DÍA-D y cuatro tests. El manifiesto original
   `02-cierre-hashes.sha256.txt` se conserva intacto y sigue cuadrando con el
   commit de cierre `53fe1370`; el estado sellado tras el fix se verifica en
   [`02-cierre-hashes.post-ci-fix.sha256.txt`](./02-cierre-hashes.post-ci-fix.sha256.txt)
   (**0 discrepancias**).
2. **Guardias de head Alembic.** Siete tests PG de `apps/api-python/tests`
   esperaban `085_analysis_outcome_feed`; actualizados a la head
   `086_analysis_profile_versions`. La guarda offline
   `test_alembic_global_head_and_revision_id_length.py` pasa con head `086`.
   (Los `migrate_to("085_analysis_outcome_feed")` de
   `test_086_analysis_profile_versions_pg.py` se mantienen a propósito: prueban
   la migración desde la revisión anterior.)
3. **Contrato OpenAPI.** `pnpm --filter @bolsa/web contract:gen` regeneró
   `apps/web/api/openapi.json` y `apps/web/src/api/schema.d.ts` (+93/+107 líneas)
   para reflejar la ruta de análisis técnico; `contract:check` posterior:
   **OK**.
4. **Ratchet de formato web.** Al ejecutar la suite completa de `apps/web`
   apareció el fallo de `src/lib/format-ratchet.test.ts`: la ficha nueva
   `technical-analysis-card.tsx` aportaba 7 llamadas `.toFixed(2)` y llevaba el
   total de producción de `src/features` a **131** frente a la línea base
   **130**. Se sustituyeron en la ficha por un auxiliar local ``fixed2`` que
   delega en `formatNumberWith` de `@/lib/format`
   (`minimumFractionDigits: 2`, `maximumFractionDigits: 2`), adecuado para
   niveles, valores de voto y múltiplos R sin divisa conocida; el total queda en
   **124** (`<= 130`). La expectativa del test de tarjeta se actualizó a la
   convención local española (`-1,00 R`). `format-ratchet.test.ts` pasa.

Revalidación local tras los fixes:

- `ruff check packages/py apps/api-python --config pyproject.toml`: **0 errores**.
- `lint-imports --config packages/py/.importlinter`: **4 contratos KEPT, 0 rotos**.
- `mypy` full-tree del gate: **Success, 679 source files**.
- `pytest` focalizado + guarda Alembic: **117 passed in 8.58s**; batería
  focalizada de ficha/medición/noticias tras el último cambio de la ficha:
  **115 passed in 13.25s**.
- Web: `contract:check` OK, `typecheck` exit 0, `lint` exit 0, suite completa
  `pnpm --filter @bolsa/web test`: **427 archivos / 3240 tests passed**,
  incluida la tarjeta (**4 passed**) y `format-ratchet.test.ts`.
- Los cambios de Ruff en los 10 ficheros son solo orden de imports; no cambian
  lógica ni salidas.

## Release tag CI — ROJO, tag inmóvil (2026-12-25 UTC)

El push del tag anotado `v2.88.253-beta` sobre `5febe911` disparó el
[Release tag CI 51751527722](https://github.com/jvelasca/Bolsa_V1/actions/runs/51751527722),
que terminó en **failure**. El tag **no se mueve**. El CI de rama del mismo SHA
sí había pasado (Python `51657843190`, Frontend `51657843216`, Optimize lab
`51657843219`, Fase 2 `51657843191`; PR equivalentes en verde).

- **`frontend`**: `Test web` con 1 timeout de 5000 ms en
  `src/features/auto-monitor/dia-d-auto-run.test.tsx:119`
  (`1 failed | 3239 passed`; `Contract check` y `Build web` skipped). El mismo
  SHA pasó Frontend CI en rama y en el push del tag (`51751527712`).
- **`playwright (mock E2E)`**: 10 failed, 1 flaky, 87 skipped, 177 passed
  (23.7 m). Los mocks genéricos responden `{ data: [] }` a la ruta nueva
  `/api/instruments/:id/technical-analysis`; `TechnicalAnalysisCard` no valida
  la forma y accede a `publication.direction`, rompiendo el render mock de
  Mercado/DECISIÓN (faltan `operativa-recomendacion-principal` y
  `market-structure-readout`). Es una regresión de contrato mock/ficha que solo
  ejercita el Release tag CI.
- **`certify`**: failure agregado por los dos jobs anteriores.
- **Push del tag `Python CI`** ([51751527682](https://github.com/jvelasca/Bolsa_V1/actions/runs/51751527682)):
  `quality`/`Pytest` con 1 fallo aislado
  (`test_index_membership_join_leave.py::test_sync_subscribed_runs_only_ready_catalog_lists`,
  `assert 1 == 2`; `1 failed, 7999 passed, 104 skipped`), no reproducido en el
  CI de rama del mismo SHA.

Consecuencia: `v2.88.253-beta` **no se declara certificado** por CI de tag;
`v2.88.252-beta` sigue siendo el último tag con Release tag CI verde. Detalle:
[`release-tag-ci-rojo.md`](./release-tag-ci-rojo.md).

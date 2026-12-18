# Remediación de limitaciones pendientes (2026-12-18)

- **Estado:** implementado y verificado localmente sobre
  `feat/dia-d-por-valor-simulador`; sin bump de versión, sin sello de evidencia y
  sin certificación de CI remoto.
- **Alcance:** verificación Python en Docker Linux, limpieza de warnings ESLint,
  desbloqueo de E2E mock omitidos y provisión de manifiestos reales de calendario
  A-07 con resolución canónica por venue.
- **Fuera de alcance (sin cambios):** pestaña `Estudios`, Gate 0 PIT histórico,
  activación de flags `AUTO_*`/`PAPER_*`, `activationAllowed=false` y dinero real.
  No se modificó `.env`; la verificación estricta de calendario se hizo pasando
  `MARKET_CALENDAR_ALLOW_LEGACY=false` al proceso de la API.

## 1. Verificación Python en contenedor Linux

En Windows local, Control de aplicaciones bloquea las DLL nativas de
`grimp._rustgrimp` (`import-linter`) y `llvmlite` (`vectorbt`/`numba`). Se añadió
`scripts/py-check-docker.mjs` y dos scripts en `package.json`:

- `imports:py:docker` → `lint-imports --config packages/py/.importlinter`
- `test:py:vectorbt:docker` → `pytest packages/py/analytics/tests/test_vectorbt_optuna.py -q`

El wrapper usa `ghcr.io/astral-sh/uv:python3.12-bookworm`, monta el repositorio,
crea el entorno con `UV_PROJECT_ENVIRONMENT=/tmp/venv`, ejecuta
`uv sync --frozen --all-packages` (no toca `uv.lock` ni el `.venv` de Windows) y
reutiliza la caché `bolsa-v1-uv-cache`.

Resultados reales:

- `imports:py:docker` → **`4 contracts kept, 0 broken`**.
- `test:py:vectorbt:docker` → **`4 passed`**.

## 2. Warnings ESLint `react-hooks/exhaustive-deps`

Se corrigieron los 24 warnings sin cambiar el comportamiento de los efectos:

- `use-backtest-url-sync.ts`: setters estables añadidos a las dependencias,
  manteniendo guards y `eslint-disable` justificados existentes.
- `backtest-assistant-controller.ts` y `backtest-list-auto-controller.ts`:
  refs/setters estables incorporados a las dependencias.
- `chart-f3-order-projection-layer.tsx`: `projection` estabilizado con
  `useMemo` y usado como dependencia del efecto.
- `decision-study-chart.tsx`, `journal-evolution-panel.tsx`, `mesa-hoy-page.tsx`,
  `mesa-incident-banner.tsx`, `list-recommendation-scores-context.tsx`:
  expresiones derivadas memoizadas antes de los hooks dependientes.
- `journal-studies-table.tsx`: `layout` incorporado a las dependencias del
  `useMemo`.

Verificación:

- `pnpm --filter @bolsa/web lint` → **0 errors, 0 warnings**.
- `pnpm --filter @bolsa/web typecheck` → **OK**.
- `pnpm --filter @bolsa/web test` → **423 archivos / 3165 tests passed**.

## 3. E2E mock desbloqueados (UI-truth / cabina / contraste)

Causa raíz: en el dock de `/trading` las secciones salvo «Recomendación»
arrancan colapsadas y no montan hijos; `auto-desk-panel` vive dentro de
«Evidencia», por lo que `openAutoDesk` devolvía `null` y los tests hacían
`test.skip`.

Cambios:

- `apps/web/e2e/helpers/cabin-cert.ts`: `openAutoDesk` pulsa la cabecera
  `operativa-section-evidencia` si es necesario, espera al panel y abre el
  `<details>` con `auto-desk-summary`, fallando explícitamente si no monta.
- `gp-e2e-v25-ui-truth-mock.spec.ts`, `gp-e2e-v26-ui-truth-hoy-mock.spec.ts`,
  `gp-e2e-v28-cabin-cert-mock.spec.ts`, `gp-e2e-v29-cabin-visual-mock.spec.ts`:
  se sustituyen los `test.skip` por aserciones reales sobre el panel AUTO; en v29
  se eliminan los `if (desk)` que silenciaban capturas.
- Fixtures de `e2e/helpers/e2e-mock-routes.ts` completados para desbloquear el
  toggle de foco de gráfico (estudio/plan con `showsPlanLevels`) y el escenario
  «Hoy Posiciones vacío» con items en Atención.
- Snapshots visuales `win32` de v29 actualizados tras revisar que el diff
  corresponde al panel AUTO abierto y visible.

Verificación (`E2E_RUN=1`, `PLAYWRIGHT_BROWSERS_PATH=$env:LOCALAPPDATA\ms-playwright`):

- `gp-e2e-v25-ui-truth-mock.spec.ts`, `gp-e2e-v26-ui-truth-hoy-mock.spec.ts`,
  `gp-e2e-v28-cabin-cert-mock.spec.ts`, `gp-e2e-v29-cabin-visual-mock.spec.ts`,
  `gp-e2e-value-dia-d-sim-mock.spec.ts`,
  `gp-e2e-v290-auto-estudio-daily-mock.spec.ts`,
  `gp-e2e-ui-estudios-mock.spec.ts` → **44 passed, 13 skipped**.
- Los 13 skipped son únicamente los tests de `gp-e2e-ui-estudios-mock.spec.ts`,
  omitidos por diseño mientras no exista contrato backend de Estudios.

## 4. Manifiestos reales de calendario A-07

### Resolución canónica de venue

`canonical_calendar_venue()` en
`packages/py/market/src/bolsa_market/market_calendar.py` normaliza aliases de
exchange y sufijos Yahoo a venues canónicos:

- `BMAD`/`MC`/`XMAD`/`.MC` → `BME`
- `XETR`/`ETR`/`.DE` → `XETRA`
- `XPAR`/`PAR`/`.PA` → `EURONEXT_PARIS`
- `XMIL`/`BIT`/`.MI` → `BORSA_ITALIANA`
- `XAMS`/`.AS` → `EURONEXT_AMSTERDAM`
- `XBRU`/`.BR` → `EURONEXT_BRUSSELS`
- `XHEL`/`.HE` → `NASDAQ_HELSINKI`
- `NYQ`/`NYSE`/`NASDAQ`/`XNYS`/`XNAS`/`NMS`/país US/sin sufijo → `US`

Ante ambigüedad no resuelta falla cerrado (`CalendarError`). El catálogo
`MarketCalendarCatalog.require()` también resuelve aliases.

La resolución se propaga a repositorios de instrumentos/listas, estado de datos,
scans, contexto operacional, fuente PIT de liquidez y al worker DÍA-D
(`dia_d_sim_run_worker.py`), que resuelve el manifiesto del venue real del
universo del run y falla cerrado si el universo mezcla venues o no resuelve
ninguno. Además, `expected_last_daily_bar` / `resolve_session_state` reciben
`as_of` por defecto (`datetime.now(UTC)`) en los llamadores de frescura para
evitar `calendar_as_of_required`.

### Generación y procedencia

Se añadió `scripts/generate_market_calendar_manifests.py` (con modo `--check`)
que usa `exchange-calendars==4.13.4` fijado como tooling de generación y
produce manifiestos `market-calendar-manifest-v1` con `source`,
`sourceVersion`, `provenance`, cobertura 2024-01-01…2027-12-31, festivos,
horarios regulares, cierres parciales reales y `digest` SHA-256 calculado por
`manifest_to_dict`. Ningún manifiesto lleva `fixtureClass`.

Manifiestos provisionados en `config/market-calendars/`:

| Venue | Calendario `exchange-calendars` | Zona | Festivos | Cierres parciales | Digest (prefijo) |
| --- | --- | --- | ---: | ---: | --- |
| `BME` | `XMAD` | `Europe/Madrid` | 20 | 8 | `sha256:e6afc0bb9cf0cd8…` |
| `XETRA` | `XETR` | `Europe/Berlin` | 28 | 4 | `sha256:70664f659f2afc0…` |
| `EURONEXT_PARIS` | `XPAR` | `Europe/Paris` | 20 | 8 | `sha256:34215a592cc21a7…` |
| `BORSA_ITALIANA` | `XMIL` | `Europe/Rome` | 30 | 0 | `sha256:e9721e365a65474…` |
| `EURONEXT_AMSTERDAM` | `XAMS` | `Europe/Amsterdam` | 20 | 8 | `sha256:b6e606f4d164cfc…` |
| `EURONEXT_BRUSSELS` | `XBRU` | `Europe/Brussels` | 20 | 8 | `sha256:76a894ea99af39d…` |
| `NASDAQ_HELSINKI` | `XHEL` | `Europe/Helsinki` | 41 | 0 | `sha256:e13d7d22bed383c…` |
| `US` | `XNYS` | `America/New_York` | 41 | 9 | `sha256:0b8b86b1eafddf5…` |

`scripts/generate_market_calendar_manifests.py --check` verifica los 8 venues y
sus digests.

### Tests y smoke estricto

- Tests nuevos/actualizados: `test_market_calendar_venues.py`,
  `test_market_calendar_catalog.py`, `test_instrument_identity_repository.py`,
  `test_dia_d_sim_run_worker.py` y
  `test_lists_calendar_degradation.py` (catálogo de 8 venues, aliases y sufijos,
  digests, festivos, cierres parciales, worker multi-venue y fail-closed fuera de
  cobertura/venue no resuelto).
- `test_lists_calendar_degradation.py` → **5 passed**.
- Smoke estricto con API en Docker (`MARKET_CALENDAR_ALLOW_LEGACY=false`,
  Postgres local):
  - `GET /api/lists` → **200**, 4 listas.
  - `GET /api/lists/estudio/quotes` → **200**, 81 filas; frescura real por
    manifiesto: `current=15`, `stale=66`; primera fila `expectedLastBarDate=2026-12-17`
    y `freshnessStatus=current`.
  - `GET /api/instruments` → **200**, 206 filas; frescura real:
    `current=113`, `stale=73`, `empty=20`.
- Smoke real de UI (`http://127.0.0.1:5173` contra la API estricta en `:8000`):
  - `/trading` → pestaña Listas con «Estudio» (81 valores); la columna Sincro
    muestra el tooltip real de frescura por manifiesto («Histórico desfasado —
    Última vela: 16 dic 2026 · Esperada: 17 dic 2026 · Barras 1D: 1315»).
  - Tras abrir la sección «Evidencia», `auto-desk-panel` existe, está `open=true`
    y visible con resumen «PANEL DE GESTIÓN AUTOMÁTICA · ASISTIDO».

## 5. Verificación final

- Pytest completo en Docker Linux (Ruff + las 6 suites `packages/py/*/tests` y
  `apps/api-python/tests`, incluido `test_vectorbt_optuna.py`): **8404 passed,
  15 skipped, 0 failed** (8038 passed/14 skipped en domain, market, application,
  analytics y api-python + 366 passed/1 skipped en ai e infrastructure).
- Ruff `All checks passed!`; mypy `Success: no issues found in 666 source files`.
- `imports:py:docker` → `4 contracts kept, 0 broken`;
  `test:py:vectorbt:docker` → `4 passed`.
- Vitest completo `423` archivos / `3165` tests; typecheck OK; lint `0 errors,
  0 warnings`.
- Playwright mock afectado + 3 specs verificadas: `44 passed, 13 skipped`
  (Estudios omitido por diseño).
- Smoke estricto API y UI descrito arriba.

## Límites y salvaguardas

- Resultados locales y reproducibles en este entorno; no sustituyen CI remoto ni
  verificación independiente.
- Los manifiestos proceden de `exchange-calendars==4.13.4` (tooling pinneado),
  no de descarga directa de webs de cada exchange. Cualquier venue sin mapeo o
  instrumento con exchange `UNKNOWN` sigue fail-closed (la UI de visualización
  puede degradar a frescura `unknown`).
- La cobertura provisionada es 2024-01-01…2027-12-31; fechas fuera de ese rango
  fallan cerradas.
- Los bloqueos de Windows para `grimp._rustgrimp` y `llvmlite.dll` siguen
  existiendo en el host; por eso esas dos comprobaciones se ejecutan en Linux
  vía Docker.
- La pestaña `Estudios` y sus E2E siguen omitidos por diseño; no se activó
  operativa AUTO/PAPER ni dinero real.

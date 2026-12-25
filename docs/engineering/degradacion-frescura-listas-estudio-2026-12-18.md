# Degradación de frescura de listas y operativa sobre «Estudio» (2026-12-18)

- **Estado:** implementado localmente sobre el árbol de trabajo; sin bump de versión,
  sin sello de evidencia y sin cambio en la autorización de AUTO/dinero real.
- **Alcance:** carga de listas/valores, catálogo/búsqueda, gate manual de compraventa
  sobre miembros de Estudio, job diario AUTO de Estudio y allowlists CSV.

## Diagnóstico

`config/market-calendars/` solo contiene `.gitkeep`. El cableado A-07 lanzaba
`CalendarError` en las lecturas de listas/catálogo (`GET /api/lists/{id}/quotes`,
`GET /api/instruments`, búsqueda) y el frontend lo convertía en «Error al cargar
lista»; además, el trade manual no recibía la fuente A-05 `liquidity_pit` y quedaba
vetado con `liquidity_pit:unavailable` incluso cuando el calendario estaba resuelto.

## Contrato acordado

1. **Lecturas de visualización (nunca 500 por calendario ausente):**
   - `_rows_to_with_meta` en `SqlAlchemyInstrumentRepository` captura `CalendarError`
     y degrada a `freshness_status="unknown"` con `expected_last_bar_date=None`.
   - `resolve_list_freshness` acepta `unknown` en el tipo de estado; sin manifiesto y
     sin opt-in sigue lanzando `CalendarError` (el fail-closed se conserva en el
     núcleo y lo degradan solo los llamadores de visualización).
   - La UI distingue error real de lista vacía y renderiza `unknown` con tooltip
     «Frescura no determinada — sin calendario de mercado».
2. **Opt-in explícito local/dev (`MARKET_CALENDAR_ALLOW_LEGACY`):**
   - Default `false`: producción sigue fail-closed.
   - Con `true`, los repositorios de instrumentos/listas y las rutas operativas
     (`GetInstrumentDataStatus`, `RunScan`, `OperationalContextBuilder`,
     `OhlcvMarketDataPort`) usan el calendario legado cuando falta manifiesto.
   - La fuente PIT de liquidez (`compute_pit_adv20` / `OhlcvPitLiquiditySource`)
     mantiene `calendar_unavailable` por defecto y solo acepta series sin manifiesto
     con `allow_legacy_calendar=True` (mismo opt-in local).
3. **Operativa manual sobre Estudio:**
   - `ExecuteGatedPortfolioTrade`, `ConfirmRecommendationIntent` (vía
     `OpeningGateCoordinator`) y `FillPendingOrder` propagan `liquidity_pit` a
     `opening_decision`; la construcción runtime compartida
     (`_build_pit_liquidity_source`) se inyecta en los tres casos de uso.
   - `get_execute_gated_portfolio_trade_use_case`, `get_confirm_recommendation_use_case`
     y `get_fill_pending_order_use_case` construyen la fuente PIT en runtime sobre
     OHLCV diarias del instrumento y su manifiesto A-07 (o calendario legado con
     opt-in), sin consultar nunca el ADV actual del catálogo.
   - Con opt-in local, `POST /api/portfolio/trade` permite compra y venta manual sobre
     un miembro de Estudio (con permiso/mandato y datos de apertura sembrados); sin
     opt-in sigue fail-closed con `sanity:unavailable`.
4. **Operativa AUTO sobre Estudio:**
   - `estudio_eod_opinion_worker.enqueue_daily_estudio_job` encola `estudio_daily`
     para cada cuenta activa del owner (dedupe por cuenta/día; reintentos acotados).
   - `estudio_watch` y `auto_orchestrator_worker` resuelven allowlists CSV por ID o
     símbolo/yahoo contra el catálogo y luego intersectan con el universo canónico
     Estudio; tokens que no resuelven a un miembro se avisan y descartan. Estudio
     sigue siendo el universo obligatorio y la allowlist nunca lo sustituye.
5. **Pestaña Estudios:** retirada de `ANALISIS_TABS` y E2E mock omitido mientras no
   exista contrato backend; `apps/web/src/features/estudios/` queda aislado.

## Verificación local (2026-12-18)

- Tests añadidos: picker de `/auto/simular-valor` (error de consulta vs vacío real),
  frescura `unknown` en `ListSyncStatusCell`, panel de listas (error con detalle vs
  vacío) y regresión de `ConfirmRecommendationIntent` con puerto PIT explícito.
- Fallo detectado y corregido durante la suite completa: `ConfirmRecommendationIntent`
  y `FillPendingOrder` no recibían `liquidity_pit` y vetaban toda apertura BUY con
  `liquidity_pit:unavailable`; se cableó la fuente runtime en ambos casos de uso y se
  añadió test de regresión. Los tres golden de ciclo de vida
  (`test_lifecycle_golden_v191/v195/v196.py`) volvieron a pasar.
- Pytest dirigido (unidad): `test_lists.py`, `test_estudio_eod_opinion_worker.py`,
  `test_estudio_allowlist_symbols.py`, `test_market_calendar_manifest.py`,
  `test_list_freshness.py`, `test_liquidity_pit.py`,
  `test_execute_gated_portfolio_trade.py` → en verde.
- Pytest dirigido (integración/workers): `test_lists_calendar_degradation.py`,
  `test_portfolio_trade_opening_gate.py`, `test_portfolio_trade_manual_lifecycle.py`,
  `test_position_policies_flow.py`, `test_auto_daily_watch_coupling.py`,
  `test_auto_orchestrator_worker.py` → en verde.
- Pytest completo (unidades + integración/workers sobre PostgreSQL local):
  **8373 passed, 15 skipped, 0 failed**; se omite
  `packages/py/analytics/tests/test_vectorbt_optuna.py` por bloqueo DLL/AppLocker de
  Windows sobre `llvmlite.dll`.
- Fallos de aislamiento detectados y corregidos en la pasada completa:
  - `packages/py/market/tests/test_remote_us_constituents.py` y
    `test_remote_intl_constituents.py` dejaban su caché global de constituents
    sembrada con fixtures tras el test; `test_lists.py` sincronizaba S&P 100 con
    esos datos falsos y chocaba con el instrumento real `AD`. Sus fixtures autouse
    ahora limpian también en teardown (`yield`).
  - Los tres tests async de
    `apps/api-python/tests/chaos/live_a7/test_exclusivity_guard.py` llevan marca
    explícita `pytest.mark.asyncio` para ejecutarse también desde la raíz.
  - Los dos escenarios de `test_a9_scheduler_process_pg_zero_human.py` desactivan
    `ESTUDIO_EOD_OPINION_ENABLED` y `AUTO_OPS_JOB_WORKER_ENABLED` en el subproceso
    scheduler: al arrancar encolaban `estudio_daily` para todas las cuentas activas
    de la BD compartida, dejando trabajos que luego reclamaba el E2E de la cadena
    diaria (`test_auto_daily_chain_full_real_e2e_pg.py`) en lugar del suyo.
  - Revalidación dirigida tras las correcciones: `24 passed` (constituents,
    exclusividad y listas) y `3 passed` (scheduler A9 + cadena diaria E2E).
- Ruff `All checks passed!`; mypy `Success: no issues found in 666 source files`;
  `import-linter` no ejecutable en este Windows local por `grimp._rustgrimp`.
- Vitest completo: `423` archivos / `3165` tests en verde (incluye los tests nuevos);
  `pnpm --filter web typecheck` OK; `pnpm --filter web lint` con `0 errors`
  (24 warnings preexistentes).
- Playwright E2E mock (`E2E_RUN=1`): `7 passed, 13 skipped` en
  `gp-e2e-value-dia-d-sim-mock.spec.ts`, `gp-e2e-v290-auto-estudio-daily-mock.spec.ts`
  y `gp-e2e-ui-estudios-mock.spec.ts` (Estudios omitido por diseño).
- Smoke local con API fresca en puerto 8011 y verificación real de UI en `:5173`
  contra `:8000`: `GET /api/lists` 200 (4 listas); `GET /api/lists/estudio/quotes`
  200 (81 filas, frescura legacy `stale`, `expectedLastBarDate=2026-12-17`);
  `GET /api/instruments` 200 (197 filas, frescura `current`). En navegador:
  `/trading` carga 4 listas y 81 filas de Estudio sin errores 500, celdas de frescura
  y diálogo manual abren/cierran sin enviar orden; `/auto/analisis` muestra 4
  pestañas sin `Estudios` y `?tab=estudios` cae a DÍA-D; `/auto/simular-valor`
  muestra picker con Cartera/Estudio, banner fecha simulada vs hoy, reproducción y
  realimentación; `/auto-monitor` carga sin errores de consola relevantes.

## Límites y salvaguardas

- Estas son comprobaciones locales; no constituyen verificación independiente ni
  certificación de CI remoto.
- No se han activado flags `AUTO_*`/`PAPER_*`, no se ha modificado
  `activationAllowed=false` y no se autoriza operativa con dinero real.
- Fuera del opt-in local, el comportamiento de producción permanece fail-closed ante
  ausencia de manifiesto A-07.
- Con opt-in legacy y sin manifiesto, el cálculo PIT de liquidez valida OHLCV,
  divisa, corte estricto, mínimo de 20 sesiones y ADV positivo, pero no dispone de
  detección de huecos de sesión del calendario versionado; es una concesión local
  explícita, nunca el modo de producción.

## Remediación posterior (2026-12-18)

- **Manifiestos reales A-07 provisionados:** `config/market-calendars/` contiene
  8 manifiestos (`BME`, `XETRA`, `EURONEXT_PARIS`, `BORSA_ITALIANA`,
  `EURONEXT_AMSTERDAM`, `EURONEXT_BRUSSELS`, `NASDAQ_HELSINKI`, `US`) generados
  con `exchange-calendars==4.13.4` pinneado, cobertura 2024-01-01…2027-12-31,
  festivos, cierres parciales y digest SHA-256 verificable con
  `scripts/generate_market_calendar_manifests.py --check`.
- **Resolución canónica por venue:** `canonical_calendar_venue()` normaliza
  aliases (`BMAD`/`MC`, `XETR`, `XPAR`, `XMIL`, `XAMS`, `XBRU`, `XHEL`, `NYQ`…)
  y sufijos Yahoo (`.MC`, `.DE`, `.PA`, `.MI`, `.AS`, `.BR`, `.HE`); los
  llamadores de frescura y el worker DÍA-D resuelven el manifiesto del venue real
  y mantienen fail-closed ante ambigüedad o fuera de cobertura.
- **Verificación estricta local:** con `MARKET_CALENDAR_ALLOW_LEGACY=false` en
  el proceso API (sin modificar `.env`), `GET /api/lists/estudio/quotes` (81
  filas: 15 `current`, 66 `stale`) y `GET /api/instruments` (206 filas: 113
  `current`, 73 `stale`, 20 `empty`) responden 200 con frescura calculada por
  manifiesto; `/trading` muestra la frescura real y el panel AUTO tras abrir
  «Evidencia».
- **Límites residuales:** `UNKNOWN` o venues sin manifiesto siguen fail-closed y
  la UI de visualización puede degradar a `unknown`; la verificación es local y
  reproducible, no certificación de CI remoto. Detalle completo en
  [`remediacion-limitaciones-pendientes-2026-12-18.md`](remediacion-limitaciones-pendientes-2026-12-18.md).

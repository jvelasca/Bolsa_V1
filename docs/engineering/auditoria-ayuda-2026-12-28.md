# Auditoría de la Ayuda in-app y sincronización con el código real

> **Fecha:** 2026-12-28 · **Rama:** `feat/adr-059-2-demo-empirica` · **Tag:** `v2.88.258-beta` · **package:** `2.11.258-beta`
> **Sync de la Ayuda tras esta auditoría:** `HELP_CONTENT_AS_OF = 2026-12-28`
> **Invariantes respetados:** `DINERO VIRTUAL` · `activationAllowed=false` · AUTO/PAPER/LIVE **OFF** por defecto · Gate 0 PIT `BLOCKED` · sin órdenes reales a broker.

## 1. Objetivo y método

1. Construir la matriz de trazabilidad **sección ↔ componente Ayuda ↔ tracker ↔ ruta real ↔ docs ↔ tests**.
2. Contrastar cada afirmación con el código y las rutas reales de `apps/web/src/app.tsx` + `app-routes.ts`.
3. Verificar que las fuentes declaradas en `HELP_SECTIONS` existen (103/103 rutas OK) y revisar enlaces de `docs/HELP.md` (102/102 OK), `docs/CURRENT_SYSTEM.md` y `README.md`.
4. Actualizar los textos desactualizados, añadir secciones para AUTO, Simular valor, Monitor AUTO, Ficha de análisis y Aprendizaje gobernado; registrar obsoletos y defectos.

## 2. Inventario de rutas reales (`apps/web/src/app.tsx`)

| Ruta | Página | ¿Cubierta por la Ayuda antes? |
| --- | --- | --- |
| `/` → `/mesa` | Redirect a Hoy | Sí (Guía / Flujo) |
| `/mesa` | `MesaHoyPage` | Sí |
| `/trading` | `ChartWorkspacePage` | Sí (Trading) |
| `/overview` | `OverviewPage` | Parcial |
| `/instruments`, `/instruments/:id` | Instrumentos / detalle | Parcial |
| `/backtests` | Laboratorio (slot) | Sí (Backtesting) |
| `/research` | `ResearchPage` (Asesor) | Parcial |
| `/screeners` | `ScreenersPage` (Señales) | Sí (Trading / Watchlist) |
| `/alerts` | `AlertsPage` | Parcial (mencionado) |
| `/accounts` | `AccountsPage` | Sí (Cuentas) |
| `/operations` | `OperationsPage` | Sí (mencionado) |
| `/operational-console` | `OperationalConsolePage` | **No** (solo «Consola» genérica) |
| `/auto-monitor` | `AutoMonitorPage` | **No** — nueva sección Monitor AUTO |
| `/auto` | `AutoHomePage` (Resumen) | **No** — nueva sección AUTO |
| `/auto/operar`, `/auto/operar/operacion/:cycleId` | `AutoOperarPage` / `AutoOperacionPage` | **No** |
| `/auto/actividad` | `AutoActividadPage` | **No** |
| `/auto/cartera` | `AutoCarteraPage` | **No** |
| `/auto/riesgo` | `AutoRiesgoPage` | **No** |
| `/auto/analisis` | `AutoAnalisisPage` | **No** |
| `/auto/simular-valor` | `AutoSimularValorPage` | **No** — nueva sección Simular valor |
| `/auto/sistema` | `AutoSistemaPage` | **No** |
| `/decision-journal` | `DecisionJournalPage` | **No** (solo mención en Hoy/léase Journal) |
| `/confirm` | `ConfirmPage` | Sí |
| `/history` | `HistoryPage` | Sí |
| `/fiscal` | `TaxReportPage` | Sí |
| `/settings` | Redirect de ajustes | Sí |
| Alias legacy: `/workspace`→`/trading`, `/dashboard`→`/overview`, `/portfolio`→`/accounts`, `/decision-board`→`/mesa?view=decisiones`, `/hoy`→`/mesa` | Redirects | Documentar como alias, no como rutas de producto |

## 3. Matriz de trazabilidad — 12 secciones existentes

| Sección (id) | Componente Ayuda | Tracker / fuente de contenido | Ruta(s) real(es) | Docs de coordinación | Tests | Veredicto inicial |
| --- | --- | --- | --- | --- | --- | --- |
| Guía de la aplicación (`guide`) | `GuideContent` + `HoyEnLaMesaBlock` + `OperatingDeskBasicBlocks` + `OperatingDeskExpertDetails` | `operating-desk-help.ts` | `/mesa`, `/trading`, `/confirm`, `/fiscal`, `/instruments`, `/backtests`, `/accounts`, `/overview` | `docs/HELP.md`, `docs/ONBOARDING.md`, `docs/UI_PLATFORM.md` | `help/hoy-en-la-mesa.test.tsx`, `help/mesa-tip-button.test.tsx` | **Desactualizado**: «tip v2.10.1-beta»; no menciona espacio `/auto` ni ficha/aprendizaje; lista de configuraciones incompleta. |
| Flujo y módulos (`workflow`) | `WorkflowModulesSection` | `operating-desk-help.ts`, `workflow-modules-section.tsx` | Todas las puertas L1 + `/instruments`, `/screeners`, `/alerts`, `/confirm`, `/operations`, `/history`, `/fiscal` | `research-lifecycle.md`, ADR-019, `dual-universes-lab-trading-design-2026-08-02.md`, `domain-language.md`, `ARCHITECTURE.md` | (cubierto indirectamente por `hoy-en-la-mesa.test.tsx`) | **Desactualizado**: «AUTO = BETA-D armar con ACTIVAR AUTO» sin espacio `/auto`; módulos omiten AUTO, Monitor, Simular valor, Journal, Consola. |
| Cuentas y efectivo (`accounts`) | `AccountsContent` | Guía inline + docs | `/accounts`, `/history`, `/operations` | `account-premises-demo-vs-paper-2026-07-31.md`, `PORTFOLIO_AND_CASH.md`, `DATA_MODEL.md` | `accounts/accounts-page.test.tsx`, `accounts/account-detail-panel.test.tsx` | **Desactualizado parcial**: afirma que «todas las cuentas operativas son DEMO» y que Paper «es futuro enlace»; no recoge `venue` Paper/Live VIRTUAL ni política Cartera AUTO v2 (D_t/C_ref) en cuenta. |
| Trading y gráficos (`trading`) | `TradingContent` + bloques operativa | `operating-desk-help.ts` | `/trading`, `/mesa`, `/confirm`, `/operations`, `/screeners` | ADR-019/020/023/024, `trading-operativa-panel-2026-08-04.md`, `estudio-*`, `WORKSPACE_PERSISTENCE.md`, `HYBRID_TRACKERS.md` | `trading/*.test.tsx` (operativa, status bar, ficha, etc.) | **Desactualizado parcial**: «AUTO execute off» genérico sin espacio AUTO; falta ficha técnica (ADR-058) y aprendizaje gobernado (ADR-059/059.2); «Freeze UI: sin paneles nuevos» superado. |
| Watchlist (Listas / Valores) (`watchlist`) | `WatchlistHelpSection` | `watchlist-lists-tracker.ts` | `/trading` (listas/valores), `/instruments` | ADR-024, `visualizados-list-ux-2026-08-06.md`, `lists-universes-design-2026-07-30.md`, `WORKSPACE_PERSISTENCE.md` | (sin test propio de contenido; cubierto por tests de listas) | **OK**: vigente; sin cambios funcionales detectados. |
| Análisis del valor (`value-analysis`) | `ValueAnalysisSection` | `value-analysis-tracker.ts` | `/instruments`, `/instruments/:id`, `/screeners` | `fa-status-and-test-plan-2026-07-31.md`, `fundamental-intelligence-engine-2026-07-30.md`, RFC-008 | `test:fa` (batería Python + web) | **OK con nota**: menciona FIE/Composite/Paper D vigentes; añadir referencia a `fundamental_pit_v1` y FA as-of D sería deseable (documentado como límite). |
| Backtesting (`backtesting`) | `BacktestingHelpSection` + `DiaDEvidenceArchiveHelpCard` + `StrategyMonitorPanel` | `backtesting-tracker.ts` | `/backtests`, `/auto-monitor` | `research-lifecycle.md`, `list-auto-ops-2026-07-29.md`, `backtesting-dia-d-premises-2026-07-31.md`, ADR-009/018/019/020/021 | `settings/backtesting-tracker.test.ts`, `backtests/*.test.*` | **Desactualizado**: (a) dice «siete puertas» y omite `p1`/costes (ADR-052); (b) «score = retorno − 0,25×DD» sin specifying base neta; (c) `BACKTESTING_NEXT` anclado a 2026-08-01; (d) «Auto completo (D) congelado» y «auto-paper D» superados por AUTO espacio/PAPER; (e) no enlaza Simular valor/Walker. |
| Plataforma IA (`ai`) | `AiPlatformSection` | `ai-platform-tracker.ts` | `/confirm`, `/backtests`, `/screeners`, `/trading` | `AI_PLATFORM_SOLUTION.md`, RFC índice/cognitivo/gobernanza/feature | `settings/ai-platform-tracker.test.ts` | **Parcial**: entradas «Auto D congelado» y «auto-paper D» superadas por el espacio AUTO (sigue `activationAllowed=false` y execute OFF). |
| Datos de mercado (`data`) | `DataCaptureSection` + `OpenConfigLink` | `data-market-tracker.ts` | `/instruments`, `/settings` (Sync/BD) | `MARKET_DATA.md`, `DATA_MODEL.md`, `seguimiento-ui-proveedores-2026-10-29.md`, ADR-002/007 | `settings/data-provider-verify.test.ts`, `market-providers-status-card.test.tsx` | **OK**: la prueba fija `DATA_PROVIDER_VERIFY` (8 pasos) y la fecha de sync (actualizada a 2026-12-28). |
| Estado gráficos (`charts-status`) | `ChartPlatformSection` | `chart-platform-tracker.ts` | `/trading` (gráfico), `/settings` | ADR-006, `CHART_DATA_BAR.md`, `WORKSPACE_PERSISTENCE.md` | (tests de gráfico / workspace) | **OK**: sin contradicciones detectadas. |
| Fiscal y comisiones (`fiscal`) | `FiscalContent` | Guía inline + docs | `/fiscal`, `/settings` (Comisiones) | `PORTFOLIO_AND_CASH.md`, `packages/shared/src/account-settings.ts` | tests web de cuentas/fiscal | **OK**: vigente. |
| Acerca de (`about`) | `AboutContent` | Guía inline + `HELP_SECTIONS` | — | `docs/HELP.md`, `docs/AI_PLATFORM_SOLUTION.md`, `README.md` | (indirecto) | **Desactualizado**: «tip v2.10.1-beta», «AUTO execute off» genérico; no declara `activationAllowed=false` ni DINERO VIRTUAL. |

### 3.1 Enlaces y referencias verificadas

- `help-registry.ts`: **103 rutas de fuentes**, todas existen en el repo (0 enlaces rotos).
- `docs/HELP.md`: 0 enlaces relativos rotos tras la sincronización.
- `README.md`: 0 enlaces relativos rotos; el bloque de estado estaba congelado en `1.44.0-beta` / 2026-09-08 y las rutas estaban desactualizadas (corregido).
- `docs/CURRENT_SYSTEM.md`: **17 enlaces relativos rotos** (11 con `../../` de más en las notas históricas L72–L75 y 6 de contenido: `../../docs/HELP.md`, `./evidence/v2.88.{146,147,148,149}/README.md` y `./auditoria-alcanzabilidad-ventana-paper-2026-10-19.md`). **Corregidos**: `./HELP.md`, `./engineering/evidence/...`, `./engineering/auditoria-alcanzabilidad-ventana-paper-2026-10-19.md` y `../...` desde `docs/`. Verificación final: **0 enlaces relativos rotos**.
- `docs/HELP.md` no contenía secciones para **AUTO**, **Simular valor**, **Monitor AUTO**, **Ficha de análisis** ni **Aprendizaje gobernado** (solo menciones sueltas de Cartera AUTO, Walker y Sim Walk).

## 4. Nuevas secciones necesarias (referencia de código)

| Nueva sección (id propuesto) | Contenido verificado contra código | Rutas | Fuentes |
| --- | --- | --- | --- |
| AUTO (`auto`) | Resumen · Operar · Actividad · Cartera · Riesgo · Análisis · Simular valor · Sistema; `AUTO_NAV` (4 puertas primarias + «Más información»); política Cartera AUTO v2 (`portfolio-auto-policy-panel.tsx`: bandas € / %, C_ref, D_t, cupos día/semana, correlación, rebalanceo, rotación, TOP auto-adopt, feedback gobernado); `AUTO_VIRTUAL_MONEY_PHRASE`; kill switch; workers OFF; `AUTO/PAPER OFF`. | `/auto` y subrutas | ADR-044, ADR-054, ADR-057, `auditoria-brecha-auto-2026-12-16.md` |
| Simular valor (`auto-simular`) | `/auto/simular-valor`: elegir valor de Cartera/Estudio o buscar por símbolo; horizonte 1 año / 5 años / máximo certificado; gate de calidad de datos; **walk-forward** (embudo ≤ D, opera Finalista #1) vs **contrafactual** (reglas de hoy hacia atrás); un run parcial no realimenta; realimentación virtual con diario; ≠ LAB «Verificar D→hoy»; dinero virtual. | `/auto/simular-valor` | ADR-055/056, `viaje-en-el-tiempo-dia-d-premisa-estudio-2026-12-19.md` |
| Monitor AUTO (`auto-monitor`) | `/auto-monitor`: Ventana actual · Operación · DÍA-D AUTO · DÍA-D as-run · Walker DÍA-D · Vigilancia · Operativa diaria; cadena SIGNAL→…→CICLO CERRADO; read-only; `NO MEDIDO` ≠ 0; Modo A retrospectiva vs Modo B walk-forward; worker SIM OFF por defecto; no envía órdenes. | `/auto-monitor` | ADR-055/056, `auto-monitor-page.tsx`, `sim-walk-honesty.ts` |
| Ficha de análisis (`technical-analysis`) | Ficha técnica en Trading/Operaciones/AUTO (`technical-analysis-card.tsx`): dirección y porcentajes, horizonte 20 velas, `threshold_first` 1h, estados `technical-analysis-no-publication` / `-empty` / `-error`, inmutabilidad del perfil, evidencia scorecard; no es una orden; no tiene publicación → no se interpreta. | `/trading`, `/operations`, `/auto/operar/...` | ADR-058, `docs/engineering/evidence/reauditoria-premisas-2026-12-25/` |
| Aprendizaje gobernado (`learning`) | Panel de aprendizaje en la ficha (`technical-analysis-learning`): propuestas, pendientes de ACK, gates, ACK humano / veto / rollback gobernado; `activationAllowed=false`, `improvementDemonstrated=false`; experimentos aislados; el ACK/rollback solo actúa sobre experimentos validados. | `/trading` (ficha) | ADR-059, ADR-059.2, `docs/CURRENT_SYSTEM.md` AsOf 2026-12-25/28 |

## 5. Hallazgos (defectos / obsolescencias)

| ID | Área | Hallazgo | Severidad | Acción |
| --- | --- | --- | --- | --- |
| H-01 | Ayuda transversal | `OPERATING_DESK_SYNC.tipLabel = "v2.10.1-beta"`, repetido en Guía, Flujo, Acerca de y trackers. paquete real `2.11.258-beta`. | Media (desactualizado) | Actualizar a versión actual y eliminar referencias al freeze UI. |
| H-02 | Ayuda transversal | No existe ninguna sección para `/auto`, `/auto/simular-valor`, `/auto-monitor`, ficha técnica ni aprendizaje. | Alta (cobertura) | Crear 5 secciones nuevas + registro + tests. |
| H-03 | Backtesting tracker | `BACKTESTING_STRATEGY_CHOICE_GUIDE`: «Siete puertas» sin `p1` ni fricción ≥22 bps; no aclara que el score del Lab usa retorno **neto** de costes. | Media (desactualizado) | Actualizar a 8 puertas y base neta (verificado en `strategy_lab_phase.py`). |
| H-04 | Backtesting tracker | `BACKTESTING_NEXT` (2026-08-01), idea «Auto completo (D) congelado» y fila `frozen` describen un estado superado. | Media (obsoleto) | Reescribir a estado actual: AUTO espacio existe pero execute OFF / `activationAllowed=false`; caminos A/B/C/D en su marco. |
| H-05 | Guía / Flujo / Cuentas | «AUTO = BETA-D armar con ACTIVAR AUTO» y «todas las cuentas operativas son DEMO; Paper = futuro» sin recoger espacio AUTO, dinero virtual ni `venue` Paper/Live VIRTUAL. | Media (desactualizado) | Corregir copy con `DINERO VIRTUAL`, `/auto`, `venue` y política de cartera v2. |
| H-06 | Acerca de | No declara `activationAllowed=false`, `AUTO/PAPER/LIVE OFF`, ni Gate 0 `BLOCKED`. | Baja (honestidad) | Añadir bloque de invariantes. |
| H-07 | docs/CURRENT_SYSTEM.md | 17 enlaces relativos rotos (11 con `../../` de más en notas históricas y 6 de contenido en `./evidence/` / `./auditoria-...` / `../../docs/HELP.md`). | Baja (doc) | Corregidos (0 rotos tras la sincronización). |
| H-08 | README.md | Bloque de estado y «Rutas frontend» congelados (1.44.0-beta, sin `/mesa`, `/auto`, `/auto-monitor`, `/decision-journal`). | Media (doc) | Actualizar bloque de estado, rutas y roadmap a 2026-12-28. |
| H-09 | docs/HELP.md | Sin mapa de las 5 secciones nuevas; sync a 2026-12-19. | Media | Añadir bloque 2026-12-28 y sincronizar fecha. |
| H-10 | Trackers IA | Varias notas «Auto D congelado» / «Congelado: auto-paper D execute» superadas por el espacio AUTO con execute OFF y `activationAllowed=false`. | Baja | Matizar sin alterar el hecho de gobernanza (OFF). |
| H-11 | Tests de Ayuda | `hoy-en-la-mesa.test.tsx` y `data-provider-verify.test.ts` fijan la fecha `2026-12-19`; se actualizan junto con `HELP_CONTENT_AS_OF`. | Info | Actualizar fecha y expectativas de copy. |

## 6. Plan de verificación (Incremento 1)

1. Tests focalizados: `pnpm --filter @bolsa/web test -- src/features/help src/features/settings/backtesting-tracker.test.ts src/features/settings/ai-platform-tracker.test.ts src/features/settings/data-provider-verify.test.ts` + features `auto`, `auto-sim-walk`, `auto-monitor`, `trading/technical-analysis-card`.
2. `pnpm --filter @bolsa/web typecheck` · `lint` · `contract:check`.
3. Smoke visual de Ayuda: abrir diálogo, recorrer las 5 secciones nuevas, comprobar consola sin errores.
4. Resultados y hallazgos residuales se anexan en este documento en la sección 7.

## 7. Resultados de la ejecución

### 7.1 Cambios aplicados

- **Ayuda nueva** (`apps/web/src/features/help/auto-help-content.tsx`): secciones `AutoHelpSection`, `AutoSimularValorHelpSection`, `AutoMonitorHelpSection`, `TechnicalAnalysisHelpSection` y `LearningHelpSection`, con fuentes verificadas y pie `HelpSourcesFooter`.
- **Registro y menú**: 5 nuevas secciones en `help-registry.ts` y `app-help-menu.tsx` (17 secciones); Guía/Trading/Cuentas actualizadas; «tip v2.10.1-beta» → `2.11.258-beta`; «AUTO execute off» genérico → DINERO VIRTUAL + AUTO/PAPER/LIVE OFF + `activationAllowed=false` + Gate 0 PIT `BLOCKED`; «freeze UI» retirado de Acerca de.
- **Trackers**: `operating-desk-help.ts` (tip, resumen, bloque experto y gobernanza); `workflow-modules-section.tsx` (tarjeta AUTO y simulación); `backtesting-tracker.ts` (8 puertas con `p1`, base neta, `BACKTESTING_NEXT`, idea `auto-paths`, fila `auto-espacio`); `ai-platform-tracker.ts` (notas AUTO/DINERO VIRTUAL coherentes); `help-content-as-of.ts` → `HELP_CONTENT_AS_OF = "2026-12-28"`.
- **Tests**: `hoy-en-la-mesa.test.tsx` y `data-provider-verify.test.ts` actualizados a fecha `2026-12-28`, `2.11.258-beta` y `DINERO VIRTUAL`.
- **Docs**: `docs/HELP.md` (sync 2026-12-28, bloque AUTO/gobernanza, ficha y aprendizaje, 5 filas nuevas en el mapa, Trading/Info); `docs/CURRENT_SYSTEM.md` (enlaces corregidos + párrafo Ayuda/AUTO y rutas `/auto`, `/auto/simular-valor`, `/auto-monitor`); `README.md` (bloque de producto 2026-12-28, tablas de docs, rutas y roadmap).

### 7.2 Verificación ejecutada

| Comprobación | Resultado |
| --- | --- |
| `pnpm --filter @bolsa/web test -- src/features/help src/features/settings/data-provider-verify.test.ts src/features/settings/backtesting-tracker.test.ts` | **4 archivos / 19 tests passed** (2026-12-28) |
| `pnpm --filter @bolsa/web test -- src/features/auto src/features/auto-sim-walk src/features/auto-monitor src/features/technical-analysis-card` | **76 archivos / 743 tests passed** |
| `pnpm --filter @bolsa/web typecheck` | **OK** (exit 0) |
| `pnpm --filter @bolsa/web lint` | **OK** (exit 0; solo warning preexistente `MODULE_TYPELESS_PACKAGE_JSON` de `eslint.config.js`) |
| `pnpm --filter @bolsa/web contract:check` | **OK** — `openapi.json` y `schema.d.ts` coinciden |
| Enlaces relativos en `docs/CURRENT_SYSTEM.md`, `docs/HELP.md`, `README.md` y este documento | **0 rotos** |
| Smoke UI de la Ayuda en `http://localhost:5173/auto` (API local caída; modo offline web) | Diálogo abierto; **17/17 secciones** renderizan con título; las 5 nuevas muestran contenido y fuentes; **0 errores** de `window.onerror`/`unhandledrejection` al recorrerlas |

### 7.3 Cierre de hallazgos del Incremento 1

| ID | Estado | Nota |
| --- | --- | --- |
| H-01 | **Cerrado** | Tip actualizado a `2.11.258-beta`; referencias al freeze UI retiradas. |
| H-02 | **Cerrado** | 5 secciones nuevas registradas, enlazadas y verificadas en smoke. |
| H-03 | **Cerrado** | Backtesting tracker: 8 puertas con `p1`, base neta y fricción ≥22 bps. |
| H-04 | **Cerrado** | `BACKTESTING_NEXT` e idea `auto-espacio` sincronizadas; fila `frozen` matizada. |
| H-05 | **Cerrado** | Guía/Flujo/Cuentas/Trading con DINERO VIRTUAL, `/auto`, `venue` y política Cartera v2. |
| H-06 | **Cerrado** | Acerca de declara AUTO/PAPER/LIVE OFF, `activationAllowed=false` y Gate 0 `BLOCKED`. |
| H-07 | **Cerrado** | 17 enlaces relativos corregidos; 0 rotos. |
| H-08 | **Cerrado** | README actualizado a 2026-12-28 con rutas y roadmap. |
| H-09 | **Cerrado** | `docs/HELP.md` sincronizado a 2026-12-28 con mapa de las 5 secciones nuevas. |
| H-10 | **Cerrado** | Trackers IA matizados sin cambiar la gobernanza (OFF). |
| H-11 | **Cerrado** | Tests de fecha/tip/DINERO VIRTUAL actualizados y en verde. |

**Residuales / límites declarados (no bloquean el cierre):** la API local estaba caída durante el smoke web, por lo que las pantallas que dependen de API muestran su estado vacío/«Sin dato todavía» (comportamiento fail-closed esperado); no se levantó PostgreSQL ni workers para esta verificación. Los enlaces `docs/` de ADRs/evidencias históricas no se han tocado y los tags permanecen inmutables.

---

## 8. Incremento 2 — Verificación funcional (2026-12-28)

> Ejecutado en local con el stack de desarrollo vivo en `http://127.0.0.1:8000` / `5173` (la API respondió en los smokes opcionales). No se activaron flags `AUTO_*`/`PAPER_*`, no se cambió `.env`, no se tocaron evidencias selladas ni tags. Los smokes opcionales de API que escriben lo hacen en registros de prueba (p. ej. `verify_dia_d_api_smoke` persistió una evidencia de prueba `id=a155309ec1a94d4bb5ca55efc`; `CORE-P` creó y limpió sus dos perfiles; `SEMI` restauró su cola).

### 8.1 Matriz de baterías y resultados

| Batería | Comando / alcance | Resultado | Clasificación |
| --- | --- | --- | --- |
| Web completa | `pnpm --filter @bolsa/web test` | **OK**; un timeout transitorio en `src/features/auto/dia-d-auto-run.test.tsx` bajo alta concurrencia; re-ejecutado aislado **6/6 passed** en 5 pasadas | Defecto de test por timeout bajo carga (no bloqueante; vigilar/aislar timers) |
| Web estáticos | `typecheck` · `lint` · `contract:check` | **OK** (`openapi.json` = `schema.d.ts`) | — |
| Decision spine | `pnpm test:decision-spine` | **636 passed** | OK |
| Daily-ops offline | `pnpm test:daily-ops:offline` | **145 + 133 + 51 + 636 + 55 passed** | OK |
| Operativa DÍA-D + CORE-R | `pnpm test:operativa` | **12 ficheros / 77 tests web**; **55 tests Python**; API smoke **PASS** (FA as-of `pointInTime=blocked`, Evidence/CORE-R heuristic, persistencia de prueba) | OK (con límite PIT `blocked` esperado) |
| SEMI DEMO | `pnpm test:semi` | **10 ficheros / 46 tests web**; **2 tests Python**; API smoke **OK** (cola F3 roundtrip y restauración) | OK |
| Coach / TOP-3 | `pnpm test:coach` | **26 ficheros / 188 tests web**; `CORE-P multi-perfil live` **PASS** (2 perfiles creados y limpiados); IBEX35 audit `passed=true · critical=0 · warn=0` | OK |
| FA / FIE | `pnpm test:fa` | **129 tests Python**; operativa FA offline **OK** (15 checks); pipeline bench **OK** (budgets holgados); boot API/FA **OK** (288 rutas); API smoke **OK** | OK |
| Optimize Lab | `pnpm test:optimize` | **169 tests Python**; OOS warm-up **OK**; **27 ficheros / 156 tests web**; API smoke **OK** | OK |
| Python completo | `pnpm test:py` | **8475 passed, 14 skipped, 4 failed** en 15m15s | **4 fallos de aislamiento de entorno/TD-PG** (ver 8.2) |

### 8.2 Clasificación de los 4 fallos de `pnpm test:py`

| Test | Error observado | Clase | Acción propuesta |
| --- | --- | --- | --- |
| `apps/api-python/tests/test_auto_v44_exit_identity_pg.py::test_migration_043_roundtrip_creates_and_drops_kill_state_and_exit_identity` | `psycopg.errors.DeadlockDetected` al ejecutar `DROP TABLE dia_d_study_feedback_journal` (AccessExclusiveLock esperando por una conexión del stack vivo) | **Defecto de higiene de tests PG / entorno**, no defecto funcional de la migración | Ejecutar la suite PG contra base aislada y stack detenido; añadir guarda que rechace base compartida (`bolsa_v1`) y/o detecte workers/API vivos antes de DDL destructivo |
| `apps/api-python/tests/test_auto_v56_auto15_data_gate_pg.py::test_migration_045_roundtrip_creates_and_drops_the_gate_state` | `DeadlockDetected` en `ALTER TABLE instrument_daily_opinions DROP COLUMN data_quality` frente a transacción del stack vivo | Ídem | Ídem |
| `apps/api-python/tests/test_portfolio_reservation_pg.py::test_migration_042_roundtrip_creates_and_drops_the_reservation_book` | `DeadlockDetected` en el mismo `DROP COLUMN data_quality` frente a otra conexión viva | Ídem | Ídem |
| `apps/api-python/tests/test_lifecycle_outbox_worker_pg.py::test_worker_fail_backoff_retry` | `assert (0 == 0 and 0 == 1)`; el 1er drenado no contabilizó el error inyectado. El propio test advierte que un drenador/scheduler worker vivo compite por la fila; `conftest.py` emitió warning de que `day-watch.json`/`.jsonl` cambiaron durante la suite por escritores vivos | **Defecto de aislamiento de tests PG / entorno**, no regresión funcional | Igual: base de test dedicada y sin workers vivos; además considerar `SKIP` explícito si se detecta stack vivo, nunca PASS silencioso |

**Hallazgos del Incremento 2:**

| ID | Severidad | Hallazgo | Acción recomendada |
| --- | --- | --- | --- |
| F-01 | **Alta (seguridad de datos de desarrollo)** | La suite `test:py` usa la misma base PostgreSQL que el stack de desarrollo (`bolsa_v1`): los tests de migraciones ejecutan `DROP TABLE`/`DROP COLUMN` y compitieron con el stack vivo hasta producir deadlocks. No hubo pérdida observable en esta ejecución (los fallos fueron en `DROP`), pero el riesgo de corrupción de datos locales es real. | **Prioridad 0**: base de datos aislada para tests (`BOLSA_TEST_DATABASE_URL`/`ALTER DATABASE ...`), guarda fail-closed si la URL no es de test, y no ejecutar `test:py` PG con stack vivo. Documentar en `docs/` y añadir script `test:py:isolated` |
| F-02 | Media (observación de entorno) | `.env` local tiene `DIA_D_SIM_RUN_WORKER_ENABLED=true`; el health devolvió `dia_d_sim_worker.workerEnabled=true` y `workerRunning=true` con `activationAllowed=false`. El código mantiene el default **OFF** (`DIA_D_SIM_RUN_WORKER_ENABLED=false`) y la Ayuda lo declara correctamente. `auto_runtime.worker_enabled=false` (AUTO off). | No cambiar `.env` sin decisión humana; documentar que el entorno local habilita el worker de simulación DÍA-D y que no equivale a activación AUTO/PAPER (sigue `NO CONFIRMED` y dinero virtual) |
| F-03 | Baja (test web) | `dia-d-auto-run.test.tsx` agotó timeout bajo concurrencia de la suite completa; aislado pasa 6/6. | Subir timeout o aislar timers/fake timers en el test; no tocar lógica del worker |

---

## 9. Incremento 2 — Obsoletos/desactualizados y plan de eliminación segura

> **No se ha borrado nada en esta auditoría.** Esta sección clasifica y entrega el plan; la ejecución queda condicionada a aprobación explícita. Regla dura: **no tocar ADRs, evidencias selladas, campañas, manifiestos, tags ni el historial**; un borrado de código solo procede con criterio E8/tests de ausencia.

### 9.1 Clasificación

| Categoría | Elementos (comprobados 2026-12-28) | Decisión |
| --- | --- | --- |
| **Eliminar ahora (P0, solo local/no versionado, tras aprobación)** | Raíz: 33 logs scratch `.log` (0,7 MB: `.pytest_full_run*.log`, `.vitest_ui_full.log`, `mutation_*.log`, `.playwright_*.log`, `a9_*.log`, etc.); scripts codemod scratch `_s110.py`, `_s110_fix.py`, `_s110_rmpass.py`; `.venv_broken/` (13,8 MB, ignorado); cachés regenerables `.pytest_cache/` (1,1 MB), `.mypy_cache/` (121,2 MB), `.ruff_cache/` (1,1 MB), `.import_linter_cache/` (0,5 MB) | **Eliminar** tras confirmar que el entorno puede regenerarlos (ninguno trackeado ni es evidencia). `git status` debe permanecer idéntico |
| **Limpiar con cuidado (P1, local)** | `logs/` (98,0 MB; solo `.gitkeep` trackeado): logs de runtime del stack local. No borrar con el stack vivo; rotar/archivar los antiguos | **Eliminar/rotar tras parar el stack**; conservar `.gitkeep` y el log activo |
| **Preservar (no borrar)** | `artifacts/` (88,8 MB, ignorado; artefactos generados; revisar si alguno es citado por campañas antes de tocarlo); `entradas_auto.csv` y `governor.json` (datos/config local del usuario); `.env` y `.secrets/`; `db-backups/`; `evidence_runs/`, `evidence_validations/`, `operability_runs/`, `validation_campaigns/`, `docs/engineering/evidence/`, `docs/adr/`, `CHANGELOG.md`, 407 tags | **Preservar** (inmutables o propiedad del usuario) |
| **Actualizar/redirigir (no borrar aún)** | Alias legacy de rutas en `apps/web/src/app.tsx`: `/hoy`→`/mesa`, `/decision-board`→`/mesa?view=decisiones`, `/workspace`→`/trading`, `/dashboard`→`/overview`, `/portfolio`→`/accounts`; `isTradingRoute` en `apps/web/src/lib/routes.ts` incluye `/workspace` | **Conservar** como compatibilidad de bookmarks; retirada futura solo con confirmación de uso, test de redirect y actualización coordinada de `routes.ts` |
| **Archivar como histórico (no borrar)** | `docs/engineering/traspaso-*.md` (470), `session-handoff-*.md` (10), `handoff-*.md` (3), roadmaps/auditorías históricas anteriores a 2026-12-16; entradas `AsOf (V2.88.x) — anterior` en `CURRENT_SYSTEM.md` y `PROJECT_STATE.md`; `docs/LEGACY.md` (marcador de stack TS retirado) | **No borrar**; en una fase editorial posterior crear índice/aviso «histórico, no fuente de verdad» o mover a archivo; nunca reescribir su contenido ni hashes citados |
| **Código legacy pendiente — preservar hasta V2+E8** | `docs/engineering/pending-delete/` (README y `inventory-r12-2026-08-21.md`): `readLegacyPendingOrders` (`use-pending-orders.ts`) y su test de migración; campos workspace `chartDataStrip` / `chartNewTabSeed` / `newChartConfigSource`; `readLegacyTimeframeFavorites`; `ChartInspectorTab` (fichero LIVE); `presetRuleGroups` (**API viva, no candidato**); migradores de storage | **PROHIBIDO PURGE**; requiere métrica de blobs, flag de migración completa, test de ausencia y fase V2 propia |
| **Ramas locales** | **85 ramas integradas en `main`** (86 contando `main`) y **36 sin integrar** (incluida la rama actual `feat/adr-059-2-demo-empirica`); 407 tags | Poda local de integradas con `git branch -d` (nunca `-D`) tras aprobación; las 36 no integradas se triagean una a una y se preservan si no están fusionadas; **no tocar remotos ni tags** |
| **Docs duplicados/solapados** | 1.613 ficheros en `docs/engineering`; 470 traspasos + 13 handoffs; auditorías/dictámenes múltiples por versión; `docs/LEGACY.md` confirma stack TS retirado | No borrar: fuentes de verdad actuales son `README.md`, `docs/HELP.md`, `docs/CURRENT_SYSTEM.md`, `docs/AI_PLATFORM_SOLUTION.md`, ADRs y campañas; los históricos quedan como evidencia |

### 9.2 Plan de eliminación seguro (orden, riesgo y verificación)

| Fase | Acción | Riesgo | Verificación posterior |
| --- | --- | --- | --- |
| **P0 — Prerrequisito de seguridad (antes de cualquier borrado)** | Implementar aislamiento de tests PG (F-01): URL de test dedicada, guarda fail-closed contra base compartida y bloqueo si hay workers vivos; documentar | Medio (toca tests/entorno) | `pnpm test:py` con stack detenido sobre base aislada debe dar 0 deadlocks; repetir los 4 tests fallidos |
| **P1 — Limpieza local segura** | Borrar los `*.log` de raíz, `_s110*.py`, `.venv_broken/`, cachés `.pytest_cache/.mypy_cache/.ruff_cache/.import_linter_cache`; tras parar el stack, rotar `logs/` | Bajo | `git status --short` sin cambios nuevos; `pnpm --filter @bolsa/web test -- src/features/help` y `pnpm --filter @bolsa/web typecheck` OK |
| **P2 — Higiene de tests web** | Corregir timeout de `dia-d-auto-run.test.tsx` (F-03) | Bajo | 5 ejecuciones aisladas + suite web completa sin timeout |
| **P3 — Documentación histórica** | Crear índice/etiqueta de archivo para traspasos/handoffs; no mover ni borrar evidencias; no reescribir AsOf históricos | Bajo | Enlaces relativos 0 rotos en README/HELP/CURRENT_SYSTEM/este doc |
| **P4 — Ramas locales** | Tras aprobación: `git branch --merged main` → `git branch -d` de las 85 integradas (revisar una a una); triage de las 36 no integradas; nunca tags | Bajo/Medio (local) | `git branch --list`, `git log --oneline -5`, rama actual intacta; los tags cuentan 407 sin cambios |
| **P5 — Legacy de storage/código** | **No ejecutar ahora**: abrir fase V2 separada con métricas de blobs y test de ausencia (pendiente de decisión) | Alto | Solo con E8 + tests de ausencia; hasta entonces `pending-delete/` se conserva tal cual |
| **P6 — Rutas legacy** | Opcional: retirar redirects solo si se confirma que no hay marcadores externos; mantener test de redirect mientras existan | Medio | Test de navegación y enlaces; actualizar `routes.ts` y ayuda si se retira |

**Criterio de cierre del plan de obsoletos:** no queda ningún ítem «eliminar ahora» sin aprobación explícita; los ítems de alto riesgo (legacy storage, evidencias, tags, ADRs) quedan intactos y documentados; las ramas no integradas no se destruyen.

### 8.3 F-02 — Estado del worker DÍA-D en el entorno local (2026-12-29)

- `.env` local (línea 29) contiene `DIA_D_SIM_RUN_WORKER_ENABLED=true`: el worker de simulación DÍA-D por valor está habilitado para `/auto/simular-valor`. El default de producto y `.env.example` sigue siendo **OFF**.
- Es independiente de la activación: `activationAllowed=false`, AUTO/PAPER **OFF**, Gate 0 PIT **BLOCKED**, sin órdenes reales a bróker; el worker de AUTO sigue `auto_runtime.worker_enabled=false`.
- La Ayuda in-app (`auto-help-content.tsx`) y `docs/CURRENT_SYSTEM.md` distinguen ya «OFF por defecto» del estado local de simulación; no se ha cambiado `.env` ni ningún flag de activación.

### 8.4 Incremento 4 — Cierre P0 (aislamiento PostgreSQL), Ayuda y smoke UI (2026-12-29)

- **F-01 cerrado en tests:** guarda fail-closed `_pg_isolation.py` invocada desde `conftest.py` (rechaza `bolsa_v1` salvo `BOLSA_TEST_DB_ISOLATED=1`/CI), runner `scripts/run-python-tests-isolated.mjs` conectado a `test:py` (crea `bolsa_v1_test_<runid>`, Alembic head, seed IBEX + fundamentos deterministas, `DROP DATABASE` en `finally`), y roundtrips destructivos 042/043/045 sobre `scratch_database` por test. **Dos ejecuciones consecutivas de `pnpm test:py`:** `8490 passed, 14 skipped, 0 fallos`; `pg_stat_activity` sobre `bolsa_v1` máximo observado **0**; base efímera eliminada en ambas.
- **F-02 documentado** en §8.3, `CURRENT_SYSTEM.md`, `auto-help-content.tsx`, `docs/HELP.md` y roadmap; `.env` sin tocar y `activationAllowed=false`.
- **Ayuda:** `help-registry.ts` sin notas «BETA-D»/freeze; nuevos tests `help-registry.test.ts` (17 secciones, 103 fuentes existen en disco, fecha = `HELP.md`), `auto-help-content.test.tsx` (5 secciones AUTO + invariantes), `app-help-menu.test.tsx` (17 secciones abren desde el menú). `src/features/help`: **5 archivos / 18 tests passed**; suite web completa **431 archivos / 3257 tests passed**; `typecheck`, `lint` y `contract:check` **OK**; `dia-d-auto-run.test.tsx` **6/6** en 5 ejecuciones.
- **Smoke operativo (API `:8011` + web `:5181`, base PostgreSQL scratch, sin workers AUTO/PAPER):** `/mesa`, `/trading`, `/auto`, `/auto/simular-valor`, `/auto-monitor`, `/confirm`, `/decision-journal` responden 200 y renderizan contenido; **17/17 secciones de Ayuda** abren con su título; **0 errores de consola**; `/api/health` con `database=ok`, `auto_runtime.worker_enabled=false`, `dia_d_sim_worker.workerEnabled=false` y `activationAllowed=false`. Único fallo de red esperado: 401 de `/api/lifecycle/integrity` sin sesión JWT (comportamiento documentado en `lifecycle-panel-query.ts`). Hallazgo corregido en UI: `getTransactions(500)` superaba el máximo de API `le=200` (422) en `operations-panel.tsx` y `auto-simular-valor-page.tsx` → ahora `200`.
- **Limpieza local:** eliminados logs scratch de raíz, `_s110*.py`, `.venv_broken/`, cachés regenerables y runtime de `logs/` (conservando `.gitkeep`); retirado `decision-board-page.tsx` y su test (sin rutas ni importadores); E2E `.skip` de Estudios se mantiene como backlog visible.

---

## 10. Contraste read-only con GitHub/config y re-baseline de Olas (2026-12-29)

Evidencia leída en solo lectura (sin `git fetch` con escritura, sin push, sin tocar PR/tags):

| Dato | Valor verificado |
| --- | --- |
| `HEAD` local / `origin/feat/adr-059-2-demo-empirica` | `442c6dab` (rama +139 commits sobre `main`) |
| `origin/main` | `04796120` |
| PR #132 (`feat/adr-059-2-demo-empirica`) | **OPEN / MERGEABLE**, no aprobada |
| CI del PR #132 | Verde del 2026-12-28 sobre `442c6dab` (Python, Frontend, Optimize) |
| Árbol local | **Cambios sin commitear** de la auditoría de Ayuda, P0 y verificación UI que GitHub no contiene: el CI verde **no certifica** el árbol local |

**Lectura correcta:** el CI verde acredita `442c6dab`, no el árbol local ni el cierre formal de requisitos. Los avances de Ola 1 presentes en código (A-01 bindings/CLI `auto_identity_audit.py`, contrato de calidad A-02/A-09, calendarios A-07, CLIs de auditoría A-03/A-05/A-10) son **candidatos a cierre**, no cierres formalmente demostrados: siguen sin ficha de cierre válida con verificador independiente (`closureApplied=false`; `overall=PASS` y `H-A01-ISO-01` pendientes en A-01; A-05 liquidez PIT pendiente). **Ola 2 sigue NO AUTORIZADA** hasta satisfacer Gate 0 PIT (`t0=2026-11-02`, Ruta A no superada) y dependencias de Ola 1; la Ruta B no está autorizada. Se mantienen `activationAllowed=false`, AUTO/PAPER **OFF**, Gate 0 PIT **BLOCKED**.

---

## 11. Incremento 3 — Referencia al roadmap ejecutable

El plan por olas para cerrar AUTO + backtesting, con el estado re-baselined a 2026-12-28, criterios de cierre, scripts/auditorías pendientes, dependencias de Gate 0 y protocolo de evidencia (SHA + prueba reproducible + prueba adversaria + evidencia hasheada + ficha de cierre + verificador independiente), está en [`./roadmap-cierre-auto-2026-12-28.md`](./roadmap-cierre-auto-2026-12-28.md).

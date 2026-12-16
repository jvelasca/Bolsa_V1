# Auditoría independiente de la remediación Ola 1 AUTO

- **Fecha:** 2026-12-16
- **Naturaleza:** auditoría independiente de solo lectura, con re-ejecución aislada en directorio temporal fuera del repositorio. No aplica cierres, no modifica la matriz maestra, el protocolo, la campaña histórica ni la campaña de remediación. El único fichero creado es este informe.
- **Objeto auditado:** campaña `validation_campaigns/auto-wave1-remediacion-2026-12-16/` y árbol exacto declarado en su `baseline.json`:
  - `HEAD`: `08925d4b561902fa7e52eb30a9aeecf5143eebf2`
  - Rama: `feat/dia-d-por-valor-simulador`
  - `dirtyDiffHash`: `sha256:d014337b633d7f8875baed142249abd03440c086d538de18d7c17affdb6739a0`
- **Salida temporal de la re-ejecución:** `C:\Users\josea\AppData\Local\Temp\ola1-remediation-audit-98471f3f` (logs, artefactos CLI, OpenAPI/schema regenerados y vectores).

> Dictamen de verificación independiente. No se aplica ningún cierre y no se altera el estado de gobernanza declarado. Los veredictos son propuesta argumentada para revisión humana.

## 1. Sujeto, atribución e integridad verificada

### 1.1 HEAD, rama y atribución

- `git rev-parse HEAD` = `08925d4b561902fa7e52eb30a9aeecf5143eebf2`; rama `feat/dia-d-por-valor-simulador`.
- Los 7 commits de Ola 1 (`6e24bd5c`, `bcb2f0f1`, `e98f4c0e`, `22892137`, `118b074a`, `528d4173`, `08925d4b`) son ancestros de `HEAD`. `main` (`04796120`) es ancestro; `PR #132` (`41532bd1`) no es ancestro de `HEAD`.
- Los SHAs fijados (`main 04796120...`, árbol local base `28b5bea4...`, PR #132 `41532bd1...`) existen y son commits.
- El árbol de trabajo está sucio: **64 ficheros rastreados modificados** y **16 ficheros no rastreados declarados** (además de `validation_campaigns/`, excluido por el método). Ambas listas coinciden exactamente con `git status --short` y con las declaradas en `baseline.json`.
- Atribución correcta: los resultados pertenecen al árbol local con el `dirtyDiffHash` declarado; no se atribuyen a `main` ni a la PR #132.

### 1.2 Recalculo de `dirtyDiffHash`

Recalculado sobre la unión ordenada de los 64 ficheros rastreados modificados y los 16 no rastreados declarados, con líneas `<ruta>:<sha256-contenido>` en UTF-8 y salto final:

- Recalculado: `sha256:d014337b633d7f8875baed142249abd03440c086d538de18d7c17affdb6739a0`
- Declarado: `sha256:d014337b633d7f8875baed142249abd03440c086d538de18d7c17affdb6739a0`
- **Coincide.** El hash se mantuvo idéntico al finalizar la auditoría.

### 1.3 Integridad de la evidencia persistida

- `validation_campaigns/auto-wave1-remediacion-2026-12-16/hashes.sha256`: **19/19** ficheros verificados, sin discrepancias ni ficheros listados ausentes o no cubiertos (salvo el propio `hashes.sha256`).
- `validation_campaigns/auto-wave1-2026-12-16/hashes.sha256`: **37/37** ficheros verificados, sin discrepancias. La campaña histórica sigue intacta y diferenciada de la nueva; no se mezclan sus hashes.
- Logs y artefactos de la nueva campaña:
  - `A01_auto_identity_audit.log` coincide JSON a JSON con `artifacts/auto_identity_audit.fixture.json` (`evidenceHash sha256:47642317c8ba2853cdd81a41b86f3848675ba210dc8b39a7a0f886e117b4b318`).
  - `A02_auto_data_integrity_audit.log` coincide JSON a JSON con `artifacts/auto_data_integrity_audit.fixture.json` (`evidenceHash sha256:fd31e56a9e76a5f50d179a006f03093ab6e652b3bf74f5efb577be6cbc4e9225`).
  - Los artefactos se distinguen como `SYNTHETIC_TECHNICAL` (`inputs.fixtureClass = SYNTHETIC_TECHNICAL`), sin presentarse como validación histórica, PIT real ni económica.
  - Los conteos de logs (`48 passed, 2 skipped`; `2 skipped` PG; `264 passed`; `154 passed`; `51 passed`; `3090 passed`; `1041 passed | 1 todo`) son coherentes con `report.json` y los checks.
  - Los checks `REQ-A-01/02/07/09.json` no contienen campo `closureApplied`; A-01 declara `INCONCLUSIVE`/`NO CERRADO` y A-02/A-07/A-09 declaran `PASS` técnico con `proposedVerdict: CERRADO`, pero `verdict: PENDIENTE_VERIFICADOR_INDEPENDIENTE` y `requirementsClosedAppliedToMaster: 0`. No hay constancia de cierre aplicado.

## 2. Re-ejecución aislada en temporal

No se cargó `.env` ni se definieron variables de base de datos. Se usó `PYTHONDONTWRITEBYTECODE=1` y `-p no:cacheprovider` en pytest.

| Comprobación | Resultado observado | Comparación con la campaña |
|---|---|---|
| A-01 suite hermética (5 ficheros) | `48 passed, 2 skipped` | Coincide |
| A-01 suite PostgreSQL aislada | `2 skipped` — `NOT_RUN` por ausencia de `AUTO_AUDIT_PG_DATABASE_URL`/`AUDIT_PG_DATABASE_URL` | Coincide; no se sustituyó por SQLite ni por `bolsa_v1` |
| A-02/A-09 suite Python (11 ficheros) | `264 passed` | Coincide |
| A-07 suite Python (10 ficheros) | `154 passed` | Coincide |
| CLI `auto_identity_audit.py` ejecutada 2 veces con `--out` temporal | `overall=PASS`, 3 checks (`AUTO-ID-01/02/03`), `report` y `evidenceHash` idénticos entre ejecuciones y con el artefacto de campaña | Coincide |
| CLI `auto_data_integrity_audit.py` ejecutada 2 veces con `--out` temporal | `overall=PASS`, 17 checks PASS, `report` y `evidenceHash` idénticos entre ejecuciones y con el artefacto de campaña | Coincide |
| CLI `--write` / `--migrate` en ambas CLI | Exitus 2, `overall=FAIL`, issue `audit_read_only_violation` | Fallo cerrado confirmado |
| Vitest web dirigido (5 ficheros) | `51 passed` | Coincide |
| Typecheck web (`tsc -b --noEmit`) | Pass (exit 0) | Coincide |
| Vitest shared completo | `108` ficheros, `1041 passed | 1 todo` | Coincide |
| Vitest web completo | Ver nota siguiente: primera ejecución con workers por defecto con fallos de timeout ajenos al cambio; re-ejecución con `--maxWorkers=6`: `414` ficheros, `3090 passed` | Coincide en la re-ejecución limpia |
| Regeneración OpenAPI/schema en temporal | `create_app().openapi()` = `266` paths / `581` schemas; igual a `apps/web/api/openapi.json` (LF normalizado) y `schema.d.ts` regenerado igual al versionado | Coincide |
| Vectores compartidos | `generate_vectors.py` reproduce exactamente `vectors.json` (`5` válidos, `22` manipulados, `3` ausentes, `8` frescura) | Coincide |

**Nota sobre la primera ejecución completa web:** con el número de workers por defecto, la ejecución agotó timeouts de entorno (`app-routes.test.ts`: timeout de 30 s; `auto-monitor.test.tsx`: timeout de 5 s y error colateral de DOM duplicado; además un `vitest-worker` agotó `fetch` de `@vite/env`). El resultado fue `3084 passed / 3 failed / 1 error`. Esos mismos tests y la suite completa pasaron en la re-ejecución aislada con `--maxWorkers=6` (`414/414` ficheros, `3090/3090` tests). Se registra la incidencia como flake de recursos del arnés, no como regresión funcional reproducible.

## 3. Verificación técnica por requisito

### A-01 — Identidad canónica transversal

**Verificado en código y pruebas:**

- `apps/api-python/scripts/auto_identity_audit.py` mapea `ResearchTrialRow.hypothesis_id` a `hypothesisId` y no a `proposalId`; carga `fills` desde `SimFillFinanceContextRow`; expone `exitOrderId` real en `reservations`; declara `bindings` con `layerStatus = "unavailable"` y lista vacía.
- `packages/py/application/src/bolsa_application/auto_identity_audit.py` emite `identity_layer_unavailable:bindings` (FAIL explícito, no PASS vacío), rechaza `layerStatus` ausente, capas no declaradas, `empty` inconsistente y estados inválidos; no inventa relaciones `trials -> proposals`.
- `apps/api-python/tests/_audit_pg_isolation.py` rechaza `bolsa_v1` (`audit_pg_not_isolated_database:bolsa_v1`) y exige variable explícita; sin variable el test queda `NOT_RUN`.
- Los tests adversarios de snapshot `--db` y de aislamiento PG pasan en la suite hermética.

**Límite no cerrado:** PostgreSQL sigue **NOT_RUN** (2 skipped). No se intentó suplirlo con SQLite ni con `bolsa_v1`. Además, el modo `--db` seguirá dando `overall=FAIL` mientras `bindings` no tenga fuente durable, porque la propia auditoría lo declara capa no medida. Eso es fail-closed honesto, pero exige decisión humana sobre si el criterio de cierre admite un FAIL explícito por capa no disponible o si debe existir una fuente durable de `bindings`.

**Veredicto independiente A-01:** **INCONCLUSIVE / NO CERRADO**. Falta ejecutar la suite PostgreSQL contra una base dedicada declarada explícitamente y revisar humanamente el tratamiento de `bindings`.

### A-02 — Contrato de calidad de datos

**Verificado en código y pruebas:**

- `opening_permission.opening_decision` adjunta contrato versionado en allow, deny, allow legado y error de construcción (fail-closed DENY con `data_quality_contract_error`); no quedan `except Exception: pass` en la ruta revisada.
- `validate_data_quality_contract` recomputa severidad, bloqueos, contadores, resumen, política y hash canónico; rechaza contratos manipulados aunque se recalcule el hash (vectores y tests).
- `auto_portfolio_snapshot` separa valor y frescura: `marketData.value = null`/`valueState = "null"` con `freshness` como dimensión separada, sin usar `"fresh"`/`"stale"` como valor.
- Journal/monitor/DTO emiten contrato de ausencia explícito (`decision_quality_missing`) ante ausencia o contrato inválido; el DTO `AutoMonitorCycleDecisionDto` expone `dataQuality` tipado y validado.
- La suite A-02/A-09 (`264 passed`) y los vectores Python/TS pasan.

**Hallazgo F1 (bloqueante para cierre estricto): rutas de decisión que omiten el contrato.**

En `packages/py/application/src/bolsa_application/execution_router.py`:

- Se llama directamente a `check_opening(...)` (líneas 1078 y 1452) sin pasar por `opening_decision`, y se construyen `RiskDecision(...)` directamente sin `data_quality` (líneas 1044, 1072, 1131, 1434, 1482).
- `RiskDecision.to_dict()` emite `"dataQuality": null` cuando `data_quality is None` (`risk_engine.py:95,108-110`), y ese diccionario se persiste/publica como `riskEngine` en linaje, sesiones de decisión y eventos (`execution_router.py:1135-1145, 1152-1163, 1173-1174, 1498, 1514, 1526-1527`).
- En la aceptación de fill se persiste `risk_decision={"verdict": "ALLOW", "reasons": ["fill"]}` sin contrato (`execution_router.py:1266-1270`).
- El evento `gate_evaluated` incluye `allowed`, `verdict` y `reasons`, pero no `dataQuality` (`execution_router.py:1120-1128`).

Por tanto, la afirmación «todas las rutas de decisión adjuntan contrato» no se cumple en esas rutas de producción: no hay relleno falso a 0, pero sí ausencia/`null` del contrato en decisiones y sesiones emitidas por `execution_router`. Debe corregirse antes de cerrar A-02 (p. ej. centralizar la construcción en un helper que adjunte contrato o ausencia fail-closed, o hacer que `RiskDecision.to_dict`/las rutas del router apliquen el contrato obligatorio, incluyendo `gate_evaluated` y la sesión `accepted`).

**Veredicto independiente A-02:** **PASS técnico en las rutas cubiertas por la remediación (opening_decision, journal, monitor, DTO, validador); NO CERRADO** mientras F1 siga abierto. No se aplica cierre.

### A-07 — Calendario de mercado versionado

**Verificado en código y pruebas:**

- `MarketCalendarManifest` valida venue, timezone, cobertura, festivos, cierres parciales, fuente, procedencia y versión; `manifest_from_dict` y `load_calendar_manifest_file` rechazan digest ausente o manipulado.
- `load_calendar_manifest_catalog` / `MarketCalendarCatalog` fallan cerrados ante ruta ausente, directorio vacío, manifiesto inválido, venue duplicado, venue desconocido y manifiestos `fixtureClass` en runtime (`allow_fixtures=False`).
- `get_market_calendar_catalog()` falla cerrada sin configuración; con el `config/market-calendars/` actual (solo `.gitkeep`) produce `CalendarError: calendar_manifest_catalog_empty:config\market-calendars`. No hay manifiestos de producción inventados.
- Propagación a producción: `dependencies.py` usa `runtime_calendar_resolver()` para repositorio, contexto operacional y servicios relacionados; `dia_d_sim_run_worker.py` inyecta `calendar_manifest_resolver=_resolve_runtime_calendar_manifest`; `v2_219_dia_d_sim_walk_s21.py` resuelve `resolve_runtime_calendar_manifest_default()` y falla con código 2; `execute_sim_walk_pack` tiene `allow_legacy_calendar=False` por defecto.
- `dia_d_sim_causality_audit.py` solo pasa `allow_legacy_calendar=True` en su arnés explícito.
- Con manifiesto: festivos excluidos, fecha fuera de cobertura falla cerrada, sesión válida sin barra falla con `calendar_session_bar_missing:<fecha>:<símbolo>`, el descriptor/digest se incorpora a `inputHash` y un manifiesto distinto cambia `inputHash`.
- Suite A-07: `154 passed`.

**Hallazgo F2 (bloqueante para cierre estricto): defaults legacy abiertos en el motor público.**

En `packages/py/application/src/bolsa_application/dia_d_sim_walk.py`, `run_mode_a` (línea 742) y `run_mode_b` (línea 812) mantienen `allow_legacy_calendar: bool = True`. El resto de capas (`_collect_trading_days`, `trading_calendar`, `_run_sim_walk_loop`, `execute_sim_walk_pack`) usan `False` por defecto. Un llamador directo de producción a `run_mode_a`/`run_mode_b` sin manifiesto puede seguir usando la unión legada de barras sin fallar cerrado, contradiciendo «el fallback legacy queda explícito para tests/compatibilidad». Debe cambiarse el default a `False` (o retirar/aislar esas firmas en tests) para que no quede una ruta de producción abierta.

**Límite operativo:** al no existir todavía un manifiesto real en `config/market-calendars/`, las rutas de producción que resuelvan calendario fallarán cerradas hasta que se provisione un manifiesto con procedencia y digest reales. Es el comportamiento buscado, pero implica que A-07 no habilita operación real por sí solo.

**Veredicto independiente A-07:** **PASS técnico en manifiesto, catálogo y rutas cableadas (worker, CLI, dependencies); NO CERRADO** mientras F2 siga abierto y no se revise humanamente la provisión del manifiesto real. No se aplica cierre.

### A-09 — Propagación Python → API/OpenAPI → shared → UI

**Verificado en código y pruebas:**

- `AutoMonitorCycleDecisionDto` (`apps/api-python/src/bolsa_api/api/v1/routes/auto_operational_monitor.py`) tipa `dataQuality`, valida/recomputa el contrato y, si falta o es inválido, publica el contrato de ausencia explícito `decision_quality_missing`/`decision_quality_invalid`.
- `auto_operational_monitor.py` adjunta el contrato al `decision` del ciclo (missing/invalid fail-closed).
- OpenAPI y `schema.d.ts` están sincronizados y la regeneración en temporal coincide exactamente (LF normalizado) con los ficheros versionados; `DataQualityContractDto` está tipado en shared (`AutoOperationalMonitorV1`/decisiones) e `InstrumentDailyOpinionV1`/`DecisionExplainViewV1`.
- El validador TS (`apps/web/src/features/auto/data-quality-contract.ts`) recomputa severidad, bloqueo, contadores, resumen, política y SHA-256 canónico; los vectores compartidos Python/TS coinciden y los contratos manipulados se rechazan.
- `AutoNoTradePanel` resuelve el contrato desde `cycles[].decision.dataQuality` y cae a ausencia fail-closed sin rellenar con 0; `DecisionExplainPanel` presenta 0 real, null/ausencia con salida propia y rechaza contratos manipulados sin publicar valores falsos.
- Vitest dirigido `51 passed`, shared `1041 passed | 1 todo`, web completo `3090 passed` (re-ejecución con workers acotados), typecheck web PASS.

**Hallazgo F3 (gap de propagación real en el panel de explicación del cockpit):**

`apps/web/src/features/trading/operativa-cockpit-card.tsx` pasa `dataQuality: opinion?.dataQuality ?? null` al `DecisionExplainView` (línea 363) y `dataQuality={explainView?.dataQuality ?? undefined}` al panel (línea 724). Sin embargo:

- `apps/api-python/src/bolsa_api/schemas/instrument_daily_opinions.py` (`InstrumentDailyOpinionDto`, líneas 27-50) **no tiene campo `dataQuality`**; el `InstrumentDailyOpinionDto` de `apps/web/api/openapi.json` tampoco lo expone.
- El tipo shared `InstrumentDailyOpinionV1` añadió `dataQuality?: DataQualityContractV1 | null`, pero no hay productor Python que lo rellene en la respuesta de dictámenes diarios.
- Por tanto, en producción el cockpit recibe siempre `opinion?.dataQuality = null` y `DecisionExplainPanel` muestra el contrato de ausencia fail-closed, no un contrato real de la decisión. El test de integración de pipeline construye la vista/panel con el contrato inyectado, pero no cubre la respuesta real de `InstrumentDailyOpinionDto`.

La cadena `decisión/journal → AutoMonitor DTO → shared → AutoNoTradePanel` sí queda verificada de extremo a extremo y es fail-closed. La cadena equivalente para `DecisionExplainPanel` vía dictamen diario queda incompleta (no hay fuga de valores falsos, pero tampoco propagación real del contrato). Debe cerrarse añadiendo `dataQuality` al DTO/servicio de dictamen diario (validado y fail-closed) o conectando el panel a una fuente que sí lo transporte.

**Veredicto independiente A-09:** **PASS técnico en tipado, OpenAPI/schema, validador TS, paridad de vectores y cadena monitor→AutoNoTradePanel; NO CERRADO** por F3 en la cadena de `DecisionExplainPanel`/dictamen diario. No se aplica cierre.

## 4. Hallazgos consolidados

| ID | Requisito | Severidad | Hallazgo | Estado recomendado |
|---|---|---|---|---|
| F1 | A-02 | Alta | `execution_router` omite contrato en `RiskDecision`/`riskEngine`/sesiones/eventos `gate_evaluated` y en sesión accepted; `to_dict` emite `dataQuality: null` | Corregir antes de cierre |
| F2 | A-07 | Alta | `run_mode_a` y `run_mode_b` mantienen `allow_legacy_calendar=True` por defecto, dejando ruta legacy abierta a llamadores directos | Corregir antes de cierre |
| F3 | A-09 | Media/Alta | `InstrumentDailyOpinionDto` no expone `dataQuality`; `DecisionExplainPanel` del cockpit recibe siempre ausencia fail-closed aunque el shared type lo declare opcional | Corregir antes de cierre |
| — | A-01 | Bloqueo de evidencia | PostgreSQL sigue `NOT_RUN` (2 skipped); `--db` seguirá en FAIL explícito mientras `bindings` sea `unavailable` | Ejecutar PG aislado declarado y decidir humanamente `bindings` |

## 5. Gobernanza mantenida sin cambios

Este informe **no aplica cierres** y no modifica ningún estado de gobernanza:

- Matriz maestra: **0/65 requisitos cerrados**; sin cambios.
- A-01: **INCONCLUSIVE / NO CERRADO**.
- A-02, A-07 y A-09: la campaña los mantiene como **PASS técnico / candidatos a cierre pendientes de verificación humana**; este informe no aplica sus cierres y recomienda no cerrarlos hasta resolver F1–F3.
- Gate 0 PIT histórico: **BLOCKED**.
- PR #132: **NO APROBADA**; merge no autorizado.
- AUTO/PAPER: **sin autorización de activación** (Ruta A aprobada, Ruta B no autorizada).
- Workers: **OFF**.
- Dinero real: **NO AUTORIZADO**.
- Campaña histórica `auto-wave1-2026-12-16` (37 hashes) y campaña de remediación `auto-wave1-remediacion-2026-12-16` (19 hashes): **intactas y diferenciadas**; no se mezclaron hashes ni se editó ninguno de sus ficheros.
- Este informe es el único fichero nuevo creado por la auditoría; el plan no se editó.

## 6. Limitaciones de la auditoría

- Evidencia basada en fixtures sintéticos etiquetados (`SYNTHETIC_TECHNICAL`); no valida historia real, PIT histórico, resultados económicos ni desbloquea Gate 0.
- A-01 PostgreSQL no se ejecutó por no existir base dedicada declarada explícitamente; no se usó SQLite ni `bolsa_v1`.
- La inspección de código es estática más la re-ejecución de tests/CLI; no se levantó la aplicación completa con API/worker/DB reales.
- La primera ejecución completa web sufrió timeouts de workers por recursos del arnés; la re-ejecución acotada a 6 workers fue limpia y reprodujo los 3090 tests.

## 7. Recomendaciones

1. Corregir F1 en `execution_router.py`/`RiskDecision.to_dict` y añadir pruebas que verifiquen que ninguna decisión/sesión/evento de ese router publica `dataQuality: null`.
2. Cambiar los defaults de `run_mode_a`/`run_mode_b` a `allow_legacy_calendar=False` o aislar el uso legacy únicamente en tests/arneses explícitos (F2).
3. Propagar el contrato de calidad real al DTO de dictamen diario (`InstrumentDailyOpinionDto` + servicio/repositorio) y cubrir la respuesta real en el test de integración del cockpit (F3).
4. Ejecutar A-01 contra una base PostgreSQL dedicada declarada explícitamente (`AUTO_AUDIT_PG_DATABASE_URL`) y decidir humanamente el tratamiento de `bindings` no disponibles.
5. Por ahora, no provisionar manifiestos de calendario inventados; cuando exista una fuente real con procedencia y digest verificables, incorporarla y repetir la verificación fail-closed.
6. Mantener sin cambios la matriz maestra, Gate 0 `BLOCKED`, PR #132 no aprobada, AUTO/PAPER sin autorización, workers `OFF` y dinero real no autorizado hasta nueva verificación independiente y decisión humana explícita.

*Dictamen emitido como auditoría independiente de solo lectura; no modifica la matriz maestra, las campañas ni el plan.*

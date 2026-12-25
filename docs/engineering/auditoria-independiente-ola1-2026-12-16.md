# Auditoría independiente de la Ola 1 AUTO (verificación de candidatos a cierre)

- **Fecha de la auditoría:** 2026-12-16 (UTC)
- **Naturaleza:** auditoría independiente, de solo lectura, con re-ejecución aislada a directorio temporal fuera del repositorio.
- **Sujeto auditado:** HEAD `08925d4b561902fa7e52eb30a9aeecf5143eebf2`, rama `feat/dia-d-por-valor-simulador`, árbol sucio preexistente.
- **Campaña contrastada:** `validation_campaigns/auto-wave1-2026-12-16/` (`auto-wave1-2026-12-16`).
- **Protocolo aplicado:** [`protocolo-revision-aceptacion-auto-2026-12-16.md`](./protocolo-revision-aceptacion-auto-2026-12-16.md) §2, §3.2, §4, §6.5 y §6.7.
- **Alcance:** verificación estática, de hashes y re-ejecución aislada de los cuatro candidatos a cierre de Ola 1: `A-01`, `A-02`, `A-07`, `A-09`.
- **No se ha modificado:** la matriz maestra, la campaña `validation_campaigns/`, los checks, los logs, los artefactos, la rama, ni ningún fichero rastreado. Este informe es el único fichero nuevo.

> Este dictamen **no aplica cierres**. Mantiene la matriz maestra en `0/65` cierres aplicados. Sus veredictos son propuesta argumentada del verificador independiente para revisión humana.

---

## 1. Sujeto auditado y atribución

| Campo | Valor verificado |
| --- | --- |
| HEAD | `08925d4b561902fa7e52eb30a9aeecf5143eebf2` (`git rev-parse HEAD`) |
| Rama | `feat/dia-d-por-valor-simulador` |
| Commits de Ola 1 como ancestros de HEAD | `6e24bd5c`, `bcb2f0f1`, `e98f4c0e`, `22892137`, `118b074a`, `528d4173`, `08925d4b` — los 7 verificados con `git merge-base --is-ancestor` |
| Ficheros acreditados en `08925d4b` | 38 ficheros comprobados con `git cat-file -e`; todos existen en el commit y `git diff --quiet HEAD` está limpio para ellos |
| Árbol sucio | 11 ficheros rastreados modificados + 4 documentos no rastreados preexistentes + `validation_campaigns/` no rastreado, exactamente los declarados en `baseline.json` |
| `dirtyDiffHash` recalculado | `sha256:b5789ee78ef3883263bf6e2400feb29ad83020eeff7a00eec638403960879716` — coincide exactamente con `report.json` y `baseline.json` |
| Método `dirtyDiffHash` | SHA-256 de la concatenación ordenada de líneas `<ruta>:<sha256>` UTF-8 de los 11 rastreados modificados + 4 no rastreados preexistentes (excluyendo `validation_campaigns/`). Verificado también en orden alfabético y en orden declarado: mismo digest |
| Matriz maestra y protocolo | No rastreados en git (no hay diff contra commit); su contenido actual forma parte del `dirtyDiffHash` verificado, por lo que no hay cambios posteriores a la línea base |
| Configuración de workers/flags | Sin cambios en `docker-compose.yml`, `.env.example` ni tests de flags fail-closed frente al árbol base `28b5bea4` en el rango auditado |
| SHAs fijados | `main 04796120`, árbol local base `28b5bea4`, PR #132 `41532bd1` existen y son `commit` |

Atribución: los commits de implementación de Ola 1 son locales sobre `feat/dia-d-por-valor-simulador`; no se atribuyen a `main` ni a la PR #132. `report.json` declara `activationAuthorized=false`, `campaignStatus=BLOCKED`, `technicalWaveStatus=PASS` y `requirementsClosedAppliedToMaster=0`.

---

## 2. Integridad de la evidencia persistida

### 2.1 Hashes de la campaña

- Se recalcularon los **37 SHA-256** de `validation_campaigns/auto-wave1-2026-12-16/hashes.sha256`: **37/37 coinciden**, 0 discrepancias, 0 ficheros ausentes.
- El único fichero del directorio no incluido en el propio manifiesto es `hashes.sha256` (esperado).
- Los cuatro artefactos de `artifacts/` coinciden con su SHA-256 declarado en `hashes.sha256`, en `checks/*.json` y en `report.json`.

### 2.2 Coherencia interna `report.json` / `checks` / `logs` / `artifacts`

- `report.json` declara 7 resultados (`A-01`, `A-02`, `A-07`, `A-09` en `PASS` con veredicto `PENDIENTE_VERIFICADOR_INDEPENDIENTE`; `A-03`, `A-05`, `A-10` en `INCONCLUSIVE` con veredicto `NO CERRADO`). Todos los checks tienen `closureApplied=false` y `proposedVerdict` coherente con `report.json`.
- Los 4 logs `A10_auto_*.log` están codificados en UTF-16 LE (redirección de PowerShell) y contienen exactamente el mismo JSON que el artefacto correspondiente (`report` y `evidenceHash` idénticos; `generatedAtUtc` idéntico al artefacto).
- Los 4 logs de idempotencia tienen `evidenceHash` y cuerpo idénticos a la primera ejecución, con `generatedAtUtc` distinto (~1,4 s después), lo que confirma dos ejecuciones reales y no una copia.
- `A10_idempotency_summary.log` es coherente con las cuatro parejas de ejecuciones (`same=True`, `overall=PASS`, `exit=0`).
- Los logs de pruebas declaran los mismos conteos que `report.json.summary.pytestInvocationSummaries`: `A01_unit_identity` 14, `A01_pg_identity` 9, `A02_A09_data_quality` 135, `A03_ohlcv_integrity` 85, `A05_liquidity_pit` 25, `A07_calendar` 111, `A10_cli_tests` 27, `T01_data_baseline` 142, `T01_sector_pit_pg` 6, `T03_indicators` 149, `A09_web_vitest` 40.

### 2.3 Re-ejecución aislada de las cuatro CLI (fixture)

Directorio temporal: `C:\Users\josea\AppData\Local\Temp\ola1-indep-aaaed650` (fuera del repositorio; no se usó `--out` sobre artefactos persistidos).

Comando por script (dos ejecuciones consecutivas por script):

```powershell
uv run --no-sync python apps/api-python/scripts/<script>.py --out <tmp>\<script>.run{1,2}.json
```

| CLI | Exit | `evidenceHash` persistido | Run 1 | Run 2 | Cuerpo `report` vs persistido |
| --- | --- | --- | --- | --- | --- |
| `auto_data_integrity_audit.py` | 0 / 0 | `sha256:fd03f411...7d437ce` | idéntico | idéntico | igual |
| `auto_identity_audit.py` | 0 / 0 | `sha256:6b6552fc...8e4658f82` | idéntico | idéntico | igual |
| `auto_lookahead_audit.py` | 0 / 0 | `sha256:20943f0e...c86043815f` | idéntico | idéntico | igual |
| `auto_indicator_audit.py` | 0 / 0 | `sha256:d10bd80e...fa96bf74` | idéntico | idéntico | igual |

- El SHA-256 del fichero de salida completo difiere entre ejecuciones solo por `generatedAtUtc` (fuera del cuerpo canónico hasheado). `report` y `evidenceHash` son idénticos entre runs y frente al artefacto persistido.
- **Fail-closed comprobado en las 4 CLI:** `--write` y `--migrate` devuelven `exit=2` con `overall=FAIL`; `--fixtures <inexistente>` devuelve `exit=2` con `overall=FAIL`.
- Lectura de `_auto_audit_common.py`: `reject_write_mode` rechaza escritura/migración; `evidenceHash` es SHA-256 de JSON canónico (orden de claves, separadores compactos); `exit_code_for` devuelve 0 solo para `PASS` y 2 en cualquier otro caso; la única escritura es el `--out` indicado.
- `test_auto_wave1_audit_clis.py` (27 tests, re-ejecutado PASS) contiene mutaciones reales de fixtures (barras OHLCV corruptas/duplicadas/futuras, calidad manipulada, identidad ambigua/huérfana/casing, serie de indicadores manipulada, manifiesto malformado, `--write`/`--migrate`) y verifica detección y `exit=2`.

### 2.4 Re-ejecución de pruebas herméticas (salida temporal)

| Bloque | Comando | Resultado re-ejecutado | Exit |
| --- | --- | --- | --- |
| A-01 unitaria | `uv run --no-sync pytest packages/py/application/tests/test_auto_identity_audit.py packages/py/infrastructure/tests/test_instrument_identity_repository.py -q` | **14 passed** (0.66 s) | 0 |
| A-02/A-09 Python | `uv run --no-sync pytest packages/py/analytics/tests/test_data_freshness.py packages/py/analytics/tests/test_data_quality_contract.py packages/py/application/tests/test_auto_v2_entry.py packages/py/application/tests/test_auto_investment_system.py packages/py/application/tests/test_opening_permission.py apps/api-python/tests/test_decision_journal_api.py apps/api-python/tests/test_auto_v51_auto10_cycle_journal_seam.py -q` | **135 passed** (10.41 s) | 0 |
| A-07 calendario/DÍA-D | `uv run --no-sync pytest packages/py/market/tests/test_market_calendar.py packages/py/market/tests/test_market_calendar_manifest.py packages/py/application/tests/test_dia_d_sim_calendar_manifest.py packages/py/application/tests/test_dia_d_sim_walk.py packages/py/application/tests/test_dia_d_sim_runs.py packages/py/application/tests/test_dia_d_sim_audit.py -q` | **111 passed** (2.50 s) | 0 |
| A-10 CLI adversariales | `uv run --no-sync pytest apps/api-python/tests/test_auto_wave1_audit_clis.py -q` | **27 passed** (24.15 s) | 0 |
| A-09 web | `pnpm --dir apps/web exec vitest run src/features/auto/data-quality-contract.test.ts src/features/auto/auto-no-trade-panel.test.tsx src/features/trading/decision-explain-panel.test.tsx src/features/auto-sim-walk/value-dia-d-simulator.test.tsx` | **40 passed en 4 ficheros** (6.47 s) | 0 |

Logs temporales de esta re-ejecución: `rerun_A01_unit.log`, `rerun_A02_A09_python.log`, `rerun_A07_calendar.log`, `rerun_A10_cli_tests.log`, `rerun_A09_web_vitest.log` en el directorio temporal citado. Los conteos coinciden con los logs persistidos.

**Suites PostgreSQL: `NOT_RUN` en esta auditoría independiente.** El `.env` local apunta a `bolsa_v1` en `localhost:5432` (base de desarrollo/aplicación, sin declaración de base dedicada aislada). El fixture PG de `test_auto_identity_chain_battery_pg.py` invoca `ensure_migrated()` (Alembic) y siembra/borra filas, por lo que su ejecución habría violado las reglas de solo lectura y de no escribir en base productiva. No se ejecutaron. La evidencia PG persistida (`logs/A01_pg_identity.log`, 9 passed) es documental y está hasheada, pero no ha sido reproducida por este verificador.

---

## 3. Fichas de verificación por requisito candidato

### 3.1 A-01 — Identidad canónica consistente en todos los subsistemas

- **Requisito (matriz):** identidad canónica consistente en todos los subsistemas; casing, colisiones y ambigüedad fail-closed.
- **Criterio literal del check (`REQ-A-01.json`):** `auto_identity_audit.py` read-only con JSON reproducible y `overall=PASS`; falla cerrada ante identidad ausente/ambigua; suites de identidad PG `PASS` en BD aislada.
- **Código acreditado:** `packages/py/application/src/bolsa_application/auto_identity_audit.py`, `auto_identity_audit.py` (CLI), `packages/py/infrastructure/src/bolsa_infrastructure/database/repositories/instrument_identity_repository.py`.
- **Prueba positiva reproducida:** 14 tests unitarios PASS re-ejecutados; CLI fixture `overall=PASS`, `AUTO-ID-01/02/03` PASS, `evidenceHash=sha256:6b6552fc...` reproducido exacto e idempotente; `tickerCollisions={BBVA:[inst-bbva-es,inst-bbva-mx]}`.
- **Prueba adversaria:** `test_auto_identity_audit.py` muta realmente el fixture: ticker ambiguo sin ID → `identity_resolution_ambiguous` FAIL; símbolo único sin ID → `identity_non_canonical_reference`; ID ausente/huérfano/casing → FAIL; colisión de mayúsculas/ID duplicado en catálogo → FAIL; referencia cruzada incoherente/ausente → FAIL; snapshot inválido/nulo → FAIL. CLI adversarial en `test_auto_wave1_audit_clis.py` detecta mutación con exit 2.
- **Evidencia persistida:** artefacto y log verificados (hashes 37/37); el artefacto está en modo fixture `SYNTHETIC_TECHNICAL`.
- **Hallazgos concretos:**
  1. **Modo `--db` con mapeo semántico incorrecto en `trials`.** `_load_db_snapshot()` de la CLI expone `ResearchTrialRow.hypothesis_id` como `proposalId`, y `_CROSS_REFS` incluye `("trials", "proposalId", "proposals")`. En el ORM, `ResearchTrialRow.hypothesis_id` tiene FK a `hypotheses.id`, no a `estudio_daily_proposals.id` (`tables.py` líneas ~1200 y ~3769). Con datos reales con `hypothesis_id` no nulo, la auditoría en modo `--db` producirá `identity_reference_missing:trials.proposalId:...` aunque la identidad sea correcta (falso positivo fail-closed) o, en el mejor caso, la comprobación cruzada trials↔proposals carece de sentido.
  2. **Capas `bindings` y `fills` sin consulta en modo `--db`.** `_load_db_snapshot()` devuelve `"bindings": [], "fills": []` hardcodeados, pese a existir `sim_fill_finance_context` (`SimFillFinanceContextRow` con `instrument_id`). Por tanto, en BD real no se auditan fills ni bindings; la cobertura de esas capas solo existe en el fixture sintético. El test PG persistido no siembra trials/fills/bindings, por lo que no detecta ninguna de las dos carencias.
  3. **Capas omitidas pasan silenciosamente.** `_rows()` devuelve `[]` si la clave de la capa no existe en el snapshot, sin emitir issue; solo la ausencia de catálogo (`identity_catalog_empty`) es FAIL. Un snapshot malformado con capas eliminadas puede aparentar PASS en esas capas.
  4. **PG no reproducido en esta auditoría (`NOT_RUN`)** por falta de base dedicada aislada declarada; el criterio literal exige suites PG PASS en BD aislada.
- **Dependencias:** `A-10` (NO CERRADO en la campaña; la parte de reproducibilidad de `evidenceHash` sí está verificada). Gate 0 `BLOCKED` no se altera.
- **Veredicto independiente A-01: NO CERRADO.** El mecanismo puro y la CLI en modo fixture están bien construidos y reproducidos, con adversarios reales. No obstante, el único modo contra datos reales (`--db`) tiene un mapeo incorrecto trials↔proposals, omite las capas `fills`/`bindings`, las capas ausentes no fallan cerradas y la evidencia PG no es reproducible por este verificador. No cumple el criterio de "todos los subsistemas" con evidencia independiente.

### 3.2 A-02 — Contrato común de calidad adjunto a cada decisión

- **Requisito (matriz):** contrato común de calidad de datos adjunto a cada decisión; distinguir 0, null, vacío, desconocido, no evaluado y no disponible.
- **Criterio literal del check (`REQ-A-02.json`):** cada decisión incluye contrato versionado con disponibilidad, faltantes, obsolescencia y versión; pruebas distinguen 0/null/desconocido; `auto_data_integrity_audit.py` PASS con fixtures adversos.
- **Código acreditado:** `packages/py/analytics/src/bolsa_analytics/cognitive/data_quality_contract.py`, `data_freshness.py`, `auto_portfolio_snapshot.py`, `auto_v2_entry.py`, `auto_investment_system.py`, `portfolio_decision_engine.py`, `risk_engine.py`, `opening_permission.py`, `apps/api-python/src/bolsa_api/api/v1/routes/auto_operational_monitor.py`, `auto_operational_monitor.py`.
- **Prueba positiva reproducida:** 135 tests Python PASS re-ejecutados (incluyen contrato de calidad, frescura, entrada AUTO, inversión, opening permission, journal API y costura de journal); CLI de integridad PASS con 17 checks, 8 casos `AUTO-DQ-*` conformes, `evidenceHash=sha256:fd03f411...` reproducido exacto e idempotente.
- **Prueba adversaria:** en `test_data_quality_contract.py`: distinción literal de 6 estados, rechazo de NaN/Infinity, `null`/vacío no declarables `available`, hash canónico y detección de manipulación, versión desconocida, contrato vacío fail-closed. En CLI: mutación del fixture (`rawValue=0` con estado `null`) detectada con `FAIL`/exit 2. Adicionalmente 27 tests CLI PASS.
- **Evidencia persistida:** verificada por hashes y reproducción CLI. `report.json` declara las pruebas en `logs/A02_A09_data_quality.log` (135 passed).
- **Hallazgos concretos:**
  1. **Rutas de decisión que pueden quedar sin contrato (fail-open).** En `opening_permission.py`, `opening_decision` solo adjunta `quality_contract` si `quality_fields` no está vacío (requiere `ohlcv` + `last_bar_timestamp` o compra con `average_daily_volume_usd`), y toda la construcción está envuelta en `try/except Exception: pass` (líneas ~593-634). Los retornos tempranos `RiskDecision(verdict="DENY", ...)` (línea 292) y el retorno `RiskDecision(verdict="ALLOW", ...)` de la ruta legacy (línea 339) salen con `data_quality=None`. Por tanto, "cada decisión incluye contrato versionado" no se cumple en todas las salidas, y un fallo al construir el contrato se silencia.
  2. **DTO API y modelos opcionales sin validación.** `AutoMonitorCycleDecisionDto.dataQuality: Any = None`: si el journal no trae `dataQuality` (filas históricas o decisiones no cubiertas) la API devuelve `None` sin declarar ausencia como contrato versionado. `PortfolioDecision.to_dict`/`RiskDecision.to_dict` también emiten `dataQuality: null` cuando el campo es `None`.
  3. **Afirmación adversaria sin prueba.** El check declara el escenario «Campo de calidad omitido o inválido en payload de decisión/journal falla cerrado», pero la lista de tests no contiene ninguno de integración: una búsqueda en `packages/py/application/tests` y `apps/api-python/tests` de `dataQuality`, `data_quality` o `data_quality_contract` fuera de `test_data_quality_contract.py` no devuelve coincidencias. El código de journal sí lanza `DataQualityContractError` si falta el contrato en `build_decision_journal_payload`, pero esa conducta no está cubierta por pruebas y los 135 passed no la acreditan.
  4. **`validate_data_quality_contract` no valida coherencia derivada.** Verifica versión, estados, valor y `contractHash`, pero no comprueba que `severity`, `blocking`, `summary.severity`, `summary.blocksNewEntry`, `summary.blocksProtectiveExit` ni `policy.thresholds` sean coherentes con los campos. Un contrato manipulado que recalcule el hash (que no es firma) con `summary.blocksNewEntry=false` y un campo `stale` sería aceptado. Además el nuevo bloqueo del contrato no gobierna los gates de producción: el único consumo de bloqueo por frescura sigue siendo `data_freshness.blocks_new_entry` en `auto_worker_safety.py`; el contrato es anotación adjunta.
  5. **Semántica discutible en `build_auto_portfolio_snapshot`.** Para `marketData`, cuando la frescura es `fresh` o `stale` se construye `valueState="available"` y `value` igual a la etiqueta textual (`"fresh"`/`"stale"`), mezclando el estado de frescura con un valor disponible. El bloqueo de apertura se conserva por `freshness="stale"`, pero el valor publicado no representa un dato de mercado.
- **Dependencias:** `A-09` y `A-10` figuran como candidato/no cerrado respectivamente; `A-10` NO CERRADO en la campaña.
- **Veredicto independiente A-02: NO CERRADO.** El contrato y su política están sólidamente implementados y probados a nivel de módulo, y la CLI reproducible lo demuestra con fixtures adversos. No cumplen el criterio literal de "cada decisión": hay rutas de `opening_permission` sin contrato y con excepciones silenciadas, el DTO/API admite `None` sin validación, falta la prueba adversaria de integración que el propio check declara y la validación de coherencia derivada del contrato es parcial.

### 3.3 A-07 — Calendario por mercado con manifiesto versionado, procedencia y digest

- **Requisito (matriz):** calendario de sesiones y festivos por mercado con manifiesto versionado, procedencia y digest; integrado en `inputHash`/replay y fail-closed fuera de cobertura.
- **Criterio literal del check (`REQ-A-07.json`):** pruebas de festivos, cambios de horario, cierres parciales y rango fuera de cobertura; versión/hash del calendario en `inputHash` verificable en replay; no se inventan sesiones; fecha fuera de cobertura o mercado desconocido falla cerrado.
- **Código acreditado:** `packages/py/market/src/bolsa_market/market_calendar.py`, `list_freshness.py`, `packages/py/application/src/bolsa_application/dia_d_sim_walk.py`, `dia_d_sim_runs.py`, `operational_context.py`, `ohlcv_integrity.py`.
- **Prueba positiva reproducida:** 111 tests de calendario/DÍA-D PASS re-ejecutados; CLI fixture `AUTO-DI-CAL` PASS (`venue=BME`, `version=bme-synthetic-2026.1`, `digest=sha256:f74923f9...`), `inputs` incluye versión/digest del calendario, `evidenceHash` reproducido exacto. `manifest_from_dict` valida digest si se aporta; `MarketCalendarManifest` exige `source`, `source_version`, `provenance`, zona IANA válida, cobertura no invertida, festivos/cierres dentro de cobertura, clase sintética si aplica.
- **Prueba adversaria:** `test_market_calendar_manifest.py` cubre digest manipulado, fuente/procedencia obligatorias, zona inválida, festivo en día laborable, cierre parcial que cambia límites/estado, DST, fuera de cobertura, descriptor de input que cambia con el manifiesto y `fixtureClass` no histórico. `test_dia_d_sim_calendar_manifest.py` cubre exclusión de festivo, replay con mismo manifiesto (mismo `inputHash`) y con manifiesto cambiado (hash distinto), y fuera de cobertura fail-closed en `run_mode_a`.
- **Evidencia persistida:** verificada por hashes y reproducción CLI.
- **Hallazgos concretos:**
  1. **Sin integración en rutas de producción ni fuente de calendario real.** `manifest_from_dict` solo se invoca en pruebas y en las CLI de auditoría (`auto_data_integrity_audit.py`, `auto_lookahead_audit.py`); no existe cargador de manifiesto en API/worker/configuración ni fichero de manifiesto de producción. El único llamador de producción encontrado de `run_mode_a` (`apps/api-python/scripts/v2_219_dia_d_sim_walk_s21.py`, línea 237) no pasa `calendar_manifest`. Los llamadores de `resolve_list_freshness` (repositorio de instrumentos) y de `resolve_session_state` (contexto operativo) tampoco pasan manifiesto. En consecuencia, las rutas reales siguen usando el calendario legacy de fin de semana/horario fijo y la unión de fechas de barras; el fail-closed fuera de cobertura/mercado desconocido solo se activa en llamadas explícitas con manifiesto (tests y CLI).
  2. **Fallback legacy codificado y activo por defecto.** `trading_calendar`/`_collect_trading_days` sin manifiesto mantienen la unión de barras; el test `test_trading_calendar_without_manifest_keeps_legacy_union` lo fija expresamente (un festivo con barra aparecería como día). El requisito "no se inventan sesiones / calendario como autoridad" no queda garantizado en el camino por defecto.
  3. **Afirmación adversaria de sesión sin barra no soportada y contradicha por el código.** El check declara «Una sesión válida sin barra no se convierte en día inventado; el calendario es la autoridad y el motor falla cerrado», pero no hay test que la cubra. Con manifiesto, `trading_calendar` devuelve todas las sesiones del manifiesto aunque no tengan barra; `_run_sim_walk_loop` itera esos días sin comprobación de barras ausentes (no falla cerrado por sesión sin barra; los marks se mantienen y la curva registra el día). El validador `validate_ohlcv_bars` puede detectar sesiones faltantes con manifiesto, pero el motor DÍA-D no lo invoca.
  4. **Fuente sintética.** El único manifiesto del repositorio es `tests/fixtures/auto-wave1/calendar.json` (`SYNTHETIC_TECHNICAL`, `source=synthetic-fixture-generator`, `bme-synthetic-2026.1`); el propio check reconoce que producción requerirá fuente real y fechas verificables. El criterio "por mercado con procedencia" solo está demostrado con fixture.
- **Dependencias:** `A-03` NO CERRADO y `A-10` NO CERRADO. Aunque la parte técnica del manifiesto pueda demostrarse con fixtures, la condición §3.2.5 del protocolo exige que las dependencias declaradas estén cerradas o no bloqueen el requisito; en este caso el check no aporta justificación independiente de no bloqueo y, además, los hallazgos 1-3 afectan al propio criterio.
- **Veredicto independiente A-07: NO CERRADO.** El manifiesto, su validación, digest y pruebas de replay son técnicamente correctos en modo opt-in con fixture. No está integrado en producción, no existe fuente real de calendario, el comportamiento por defecto sigue siendo legacy, la afirmación de fail-closed ante sesión sin barra no está probada y no se cumple la integración/replay en las rutas reales.

### 3.4 A-09 — Frescura y calidad compartidas entre decisión, API y UI

- **Requisito (matriz):** frescura y calidad diferenciadas entre decisión, API y UI; política única de caducidad/severidad; distinguir 0, null, vacío, desconocido, no medido y obsoleto sin relleno a cero.
- **Criterio literal del check (`REQ-A-09.json`):** política única de caducidad/severidad compartida entre decisión, API y UI; pruebas distinguen 0, null, desconocido y obsoleto; sin relleno a cero; prueba adversaria de UI que intenta renderizar ausencia como 0 rechazada.
- **Código acreditado:** `data_quality_contract.py`, `data_freshness.py` (alias único `FreshnessPolicy = QualityPolicy`), `apps/web/src/features/auto/data-quality-contract.ts`, `auto-no-trade-panel.tsx`, `decision-explain-panel.tsx`, `packages/shared/src/cognitive/decision-explain-view.ts`, `auto_operational_monitor.py` y ruta API.
- **Prueba positiva reproducida:** 135 tests Python PASS re-ejecutados; 40 tests web PASS en 4 ficheros re-ejecutados; CLI de integridad PASS con 8 casos `AUTO-DQ-*` y `evidenceHash` reproducible.
- **Prueba adversaria:** en web, `data-quality-contract.test.ts` verifica 0 real vs seis ausencias con salidas distintas, ausencia de `?? 0`, contrato ausente/versión desconocida/estado inválido/hash vacío fail-closed, y salida protectora nunca bloqueada; los tests de panel renderizan contrato inyectado y ausencia sin "0". En Python, `test_stale_and_unknown_block_entry_but_never_protective_exit` y `test_freshness_thresholds_exact_and_edge_states`, más detección de manipulación en CLI. Verificado por búsqueda que los helpers y paneles no contienen `?? 0`/`|| 0`.
- **Evidencia persistida:** verificada por hashes y reproducción web/Python/CLI.
- **Hallazgos concretos:**
  1. **La UI de producción no recibe el contrato.** `AutoNoTradePanel` renderiza `AutoNoTradeExplanationView` sin pasar la prop `dataQuality` (líneas ~300-313 de `auto-no-trade-panel.tsx`), por lo que en producción el bloque de calidad muestra siempre `Sin contrato de calidad`. `operativa-cockpit-card.tsx` (línea 720) renderiza `DecisionExplainPanel` sin `dataQuality` y ningún productor asigna `DecisionExplainViewV1.dataQuality` (solo está añadido como campo opcional al tipo en `packages/shared/src/cognitive/decision-explain-view.ts`). Los tests web inyectan `dataQuality` directamente en los componentes; no hay prueba de extremo a extremo desde decisión/journal/API hasta UI. El tipo compartido `AutoMonitorCycleDecisionV1` y el esquema generado de la API tampoco incorporan `dataQuality` (solo el DTO Python y el read-model emiten el campo).
  2. **El helper web no verifica el hash ni la coherencia del contrato.** `isDataQualityContract` solo exige que `contractHash` sea una cadena no vacía; no recalcula el SHA-256 canónico (a diferencia de `validate_data_quality_contract` en Python), no valida valores de `severity`, ni la coherencia de `summary`/`blocking`/`policy.thresholds`, ni restringe tipos de `value` en estado `available`. Los tests usan `contractHash: "sha256:unit"`, lo que confirma que no se valida integridad. Un contrato manipulado con forma válida sería aceptado y presentado como válido; hay deriva de validación entre Python y TS.
  3. **No existe política de umbrales/severidad en TS ni prueba de paridad cruzada.** El TS comparte constantes de versión y estados, pero no duplica la lógica de clasificación de frescura/severidad; la "política única compartida" descansa en Python y en que la UI solo pinta lo que recibe. No hay test que compare constantes/reglas Python vs TS, por lo que la afirmación del check «misma versión de contrato y política en backend, API y UI (verificada por pruebas)» no está respaldada por una prueba de paridad.
  4. **Detalle menor de presentación:** `presentQualityValue` usa `blocksNewEntry: options?.blocksNewEntry ?? false` para estado `available` sin opciones; no afecta a los gates reales, pero difiere del valor fail-closed por defecto de los estados ausentes.
- **Dependencias:** `A-02` (NO CERRADO según este dictamen) y `A-10` NO CERRADO; H-04/H-08 de UI integral quedan fuera de Ola 1 (declarado).
- **Veredicto independiente A-09: NO CERRADO.** La política Python, el helper web y los paneles están bien probados con contrato inyectado y sin relleno a cero. En cambio, la UI de producción no está conectada al contrato real, el helper TS no valida el hash/coherencia que Python exige y no hay prueba de paridad ni de integración decisión→API→UI; la dependencia con A-02/A-10 tampoco está cerrada.

---

## 4. Resultado global de la verificación independiente

| Requisito | Comprobación técnica en fixture | Reproducción independiente CLI/tests | Veredicto independiente | Motivo resumido |
| --- | --- | --- | --- | --- |
| A-01 | PASS | CLI y 14 unitarios PASS; PG `NOT_RUN` | **NO CERRADO** | Modo `--db` con mapeo trials→proposals incorrecto, `fills`/`bindings` vacíos, capas ausentes no fallan, PG no reproducido |
| A-02 | PASS | CLI y 135 tests PASS | **NO CERRADO** | `opening_permission` puede omitir contrato y silencia excepciones, API/DTO admite `None`, falta prueba adversaria de integración declarada, validación derivada parcial |
| A-07 | PASS | CLI y 111 tests PASS | **NO CERRADO** | Sin integración en producción ni fuente real; fallback legacy activo; afirmación de fail-closed por sesión sin barra no probada; dependencias A-03/A-10 no cerradas |
| A-09 | PASS | CLI, 135 Python y 40 web PASS | **NO CERRADO** | UI de producción no recibe `dataQuality`; helper TS no valida hash/coherencia; sin prueba de paridad/integración API→UI; dependencias A-02/A-10 no cerradas |

**Valoración de la campaña comunicada:** la Ola 1 es internamente coherente en su evidencia sintética: 37/37 hashes correctos, `dirtyDiffHash` correcto, cuatro `evidenceHash` reproducidos byte a byte en cuerpo y de forma idempotente, fail-closed de las CLI verificado y conteos de tests coincidentes. Esos resultados sostienen el **PASS técnico de la campaña sobre fixtures sintéticos** declarado en `report.json`, pero no convierten a los cuatro candidatos en `CERRADO` conforme al protocolo §2 y §3.2: existen carencias de alcance real/integración y una prueba adversaria declarada sin respaldo, además de evidencia PG no reproducible en entorno aislado por este verificador.

### Estados que NO se modifican

- Matriz maestra AUTO (`docs/engineering/auditoria-maestra-auto-2026-12-16.md`): **0/65 cierres aplicados**, sin editar.
- Gate 0 PIT histórico: **BLOCKED**.
- PR #132 (`41532bd1`): **NO APROBADA**; merge no autorizado.
- Activación AUTO/PAPER: **NO AUTORIZADA**; workers **OFF**; dinero real **NO AUTORIZADO**.
- Requisitos no candidatos de la campaña `A-03`, `A-05`, `A-10`: **NO CERRADOS** (sin cambio).
- Campañas históricas citadas: intactas (no tocadas).

---

## 5. Limitaciones de esta auditoría

1. **Fixtures sintéticos:** todos los artefactos y pruebas herméticas usan `fixtureClass=SYNTHETIC_TECHNICAL`; no validan historia PIT real, resultados económicos ni idoneidad de datos históricos. Gate 0 sigue bloqueado.
2. **PostgreSQL aislado no disponible/declarado:** las suites PG (`A01_pg_identity`, T01_sector_pit_pg y el resto de `*_pg.py`) se declaran `NOT_RUN`; no se ejecutaron migraciones ni escrituras en la base local `bolsa_v1`. La evidencia PG persistida no ha sido certificada por re-ejecución independiente.
3. **Artefactos no certificables como históricos:** los PASS de Ola 1 son técnicos sobre fixtures etiquetados; no sustituyen la validación histórica de `A-03`, `A-05` ni `A-10`.
4. **Entorno:** Windows (PowerShell); los logs CLI persistidos están en UTF-16 LE por redirección de shell, lo que no afecta a su contenido JSON pero impide comparación byte a byte directa con el artefacto UTF-8; la comparación se hizo estructuralmente (cuerpo y `evidenceHash` idénticos).
5. **Diferencia de línea de comandos web:** la verificación web se ejecutó con `pnpm --dir apps/web exec vitest run ...` (equivalente funcional a `pnpm --filter @bolsa/web exec vitest run ...`) con idéntico resultado de 40 tests.
6. **Pruebas no ejecutadas fuera del alcance:** no se re-ejecutaron suites de `A-03`, `A-05`, `A-10` (T01/T02 históricos) ni E2E/Playwright; este dictamen solo evalúa los cuatro candidatos de cierre de Ola 1.
7. **Salidas temporales:** las re-ejecuciones escribieron únicamente en `C:\Users\josea\AppData\Local\Temp\ola1-indep-aaaed650`; no se modificaron ficheros rastreados ni la campaña persistida (verificado con `git status --short` tras la auditoría).

---

## 6. Recomendaciones para una futura candidatura a cierre

- **A-01:** corregir el mapeo de `trials` en `_load_db_snapshot` (no usar `hypothesis_id` como `proposalId`), consultar `sim_fill_finance_context` y las bindings reales, tratar capas ausentes como FAIL y re-ejecutar las suites PG en una base aislada declarada con log reproducible.
- **A-02:** hacer obligatoria la presencia de contrato en toda decisión (incluidos retornos tempranos de `opening_permission`) y eliminar el `except Exception: pass`; endurecer `validate_data_quality_contract` para recomputar coherencia de `summary`/`blocking`/`severity`; añadir pruebas de integración de journal/decisión/API con casos de contrato omitido/manipulado; corregir la semántica de `marketData` en el snapshot.
- **A-07:** definir y cargar un manifiesto real por mercado con procedencia versionada; propagarlo en los caminos de producción (DÍA-D, frescura de listas, contexto operativo) y eliminar/limitar el fallback legacy para producción; añadir la prueba y el comportamiento fail-closed ante sesión válida sin barra.
- **A-09:** conectar `dataQuality` desde el read-model/API hasta los paneles de producción (`AutoNoTradePanel`, `DecisionExplainPanel`/cockpit); validar en TS la integridad canónica del contrato y coherencia del resumen; añadir prueba de paridad Python/TS y prueba E2E de procedencia del contrato.
- **Gobernanza:** mantener `0/65`, Gate 0 `BLOCKED`, PR #132 no aprobada, workers OFF y sin dinero real hasta verificación independiente posterior y decisión humana explícita.

---

*Dictamen emitido como auditoría independiente de solo lectura; no modifica la matriz maestra ni aplica cierres.*

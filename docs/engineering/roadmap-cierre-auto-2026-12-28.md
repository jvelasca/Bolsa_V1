# Roadmap ejecutable de cierre AUTO y backtesting (olas 1–7)

> **Fecha:** 2026-12-28 · **Rama:** `feat/adr-059-2-demo-empirica` · **Tag:** `v2.88.258-beta` · **package:** `2.11.258-beta`
> **Base:** [`auditoria-brecha-auto-2026-12-16.md`](./auditoria-brecha-auto-2026-12-16.md), [`auditoria-maestra-auto-2026-12-16.md`](./auditoria-maestra-auto-2026-12-16.md), [`protocolo-revision-aceptacion-auto-2026-12-16.md`](./protocolo-revision-aceptacion-auto-2026-12-16.md), [`nota-estado-gate0-siguientes-pasos-2026-12-17.md`](./nota-estado-gate0-siguientes-pasos-2026-12-17.md), ADR-054/055/056/057/058/059 y [`auditoria-ayuda-2026-12-28.md`](./auditoria-ayuda-2026-12-28.md).
> **Naturaleza:** planificación ejecutable. No implementa código ni autoriza activación, merge de PR #132, Ruta B, workers AUTO/PAPER ni dinero real.

## 0. Invariantes no negociables

| Invariante | Regla |
| --- | --- |
| Dinero | **DINERO VIRTUAL** únicamente; dinero real/LIVE fuera de este plan. |
| Activación | `activationAllowed=false`; AUTO/PAPER/LIVE **OFF** por defecto; ningún cierre técnico autoriza activación. |
| Workers | Workers AUTO/PAPER OFF por defecto; cualquier prueba destructiva o con worker real se ejecuta en base aislada. Nota: el `.env` local tiene `DIA_D_SIM_RUN_WORKER_ENABLED=true` (worker de simulación DÍA-D, `activationAllowed=false`); el default de código sigue OFF y no equivale a activación |
| Gate 0 PIT | **BLOCKED / NO SUPERADO** (`t0=2026-11-02`); Ruta A aprobada exige recepción real verificable `<= 2026-11-02`, 81/81 instrumentos, procedencia/versión/hash/mapping canónico y verificador independiente; Ruta B **NO AUTORIZADA**; sin retrofechar `retrieved_at`. |
| Evidencia | Evidencias históricas, campañas `validation_campaigns/auto-*`, `operability_runs/gate0-*`, ADRs, manifiestos y **407 tags** son inmutables: solo añadir campañas nuevas. |
| PR #132 | `feat/dia-d-por-valor-simulador-funcional` (`41532bd1`) **NO APROBADA**; su aceptación es un acto separado. |
| Decisión humana | Aceptación técnica, aceptación operativa y autorización de activación son actos separados; ningún agente/IA se autopromociona. |

### Protocolo de cierre por requisito (obligatorio)

Cada requisito solo pasa a `CERRADO` con las **seis condiciones** del protocolo §3.2:

1. SHA exacto de atribución (árbol limpio o `dirtyDiffHash` declarado).
2. Prueba reproducible ejecutada con PASS en las condiciones exigidas.
3. Prueba adversaria específica con fallo seguro.
4. Evidencia persistida, hasheada, fechada y enlazada al ID (campaña nueva, `hashes.sha256`, manifiesto, salida JSON).
5. Criterio de cierre y dependencias satisfechas (sin convertir `NOT_RUN`/`BLOCKED`/`INCONCLUSIVE` en PASS).
6. El cierre no implica activación ni cambia PR #132, dinero real o límites.

**Ficha de cierre + verificador independiente** obligatorios. La matriz histórica `auditoria-maestra-auto-2026-12-16.md` no se reescribe: se crea una campaña de re-baseline y una matriz derivada nueva.

---

## 1. Re-baseline verificado a 2026-12-28

> **Contraste read-only GitHub/config (2026-12-29):** `HEAD` local y `origin/feat/adr-059-2-demo-empirica` en `442c6dab`; `origin/main` en `04796120` (+139 commits); PR #132 **OPEN/MERGEABLE**, no aprobada; CI verde del 2026-12-28 solo sobre `442c6dab`. El árbol local tiene cambios sin commitear de la auditoría de Ayuda, por lo que el CI verde no certifica el árbol local. Ola 1: avances **candidatos a cierre** (no cierres formalmente demostrados; `closureApplied=false`). **Ola 2 NO AUTORIZADA** hasta satisfacer Gate 0 PIT y dependencias; `activationAllowed=false`, AUTO/PAPER OFF, Gate 0 PIT BLOCKED, Ruta B no autorizada. Detalle en [`auditoria-ayuda-2026-12-28.md`](./auditoria-ayuda-2026-12-28.md) §9.

La auditoría de brecha del 2026-12-16 cerró con **0/65 requisitos**, Gate 0 `BLOCKED`, **18** requisitos bloqueados por Gate 0 y **47** avanzables con fixtures/BD aislada. Entre el 2026-12-16 y el 2026-12-28 la rama actual acumula **139 commits** sobre `main` (`04796120`), con avances reales en la Ola 1 que **no están adjudicados** en la matriz histórica:

| Área | Estado real verificado (2026-12-28) | Implicación para el roadmap |
| --- | --- | --- |
| A-01 identidad | CLI `apps/api-python/scripts/auto_identity_audit.py`; bindings durables; campañas `auto-wave1-a01-*`; borrador [`ficha-cierre-a01-borrador-2026-12-17.md`](./ficha-cierre-a01-borrador-2026-12-17.md): `overall=PASS` no demostrado, auditoría independiente de `H-A01-ISO-01` pendiente → **NO CERRADO**, `closureApplied=false` | Re-baseline + verificación independiente; no reclamar cierre |
| A-02 / A-07 / A-09 | Contrato de calidad (`packages/py/analytics/src/bolsa_analytics/cognitive/data_quality_contract.py`, `data-quality-contract-v1`), calendarios A-07 por venue (8 manifiestos en `config/market-calendars/`, `MARKET_CALENDAR_ALLOW_LEGACY=false` validado) y frescura/opinión diaria; auditoría independiente F1–F3: **PASS técnico, candidatos a cierre, sin cierre aplicado** | Formalizar fichas de cierre + verificación independiente si procede; mantener `closureApplied=false` hasta adjudicación |
| A-03 / A-05 / A-10 | CLIs `auto_data_integrity_audit.py`, `auto_lookahead_audit.py`, `auto_indicator_audit.py`, `auto_identity_audit.py` en `apps/api-python/scripts/` (fixture hermético + `--db` read-only; rechazan `--write`/`--migrate`); tests `apps/api-python/tests/test_auto_wave1_audit_clis.py`; A-05 sigue con fallback PIT de liquidez pendiente | Completar evidencia/verificador y cerrar brecha A-05 con lectura PIT fail-closed |
| A-04 / A-06 / A-08 | Sin fuente sectorial histórica PIT, sin manifiesto PIT de universo ni proveedor FX PIT histórico | **Bloqueados por Gate 0**; solo preparar fixtures etiquetados y consumo fail-closed |
| Infraestructura | `scripts/py-check-docker.mjs` + `imports:py:docker` (4 contratos, 0 rotos) + `test:py:vectorbt:docker` (4 passed); ESLint web 0 warnings (remediación 2026-12-18); E2E mock 44 passed / 13 skipped (Estudios sin contrato backend) | Base de verificación reproducible; no confundir PASS local con certificación de release |
| Ola 2 | Scripts propuestos `auto_allocator_audit.py`, `auto_correlation_audit.py`, `auto_sell_protection_audit.py`, `auto_execution_reconciliation.py` **no existen**; `portfolio_verdict` y semántica `dia_d_oos_supported` **ausentes**; `InMemoryMandateMutator` sigue en `portfolio_auto_feedback.py` / `auto_orchestrator_worker.py` | Ola 2 no iniciada; es la siguiente ola de implementación tras cerrar/re-baselinar Ola 1 |
| Olas 3–7 | Implementación parcial/no certificada; `AUTO_*.md` en `docs/engineering`: **0/16**; Gate 0 `BLOCKED` | Mantener orden por dependencias; no abrir Ola 7 |

**Paso 0 obligatorio — campaña de re-baseline `auto-rebaseline-2026-12-28`:**

1. Congelar SHA de partida y ejecutar sobre base aislada las suites de Ola 1 (`test_auto_wave1_audit_clis.py`, `test_auto_identity_audit_*`, data-quality, calendarios) y guardar salidas hasheadas.
2. Emitir matriz derivada (no editar la histórica) con columna «candidato a cierre / cerrado / bloqueado» y `closureApplied=false` por defecto.
3. Para A-01/A-02/A-03/A-07/A-09/A-10: fichas de cierre separadas con verificador independiente; resolver expresamente las limitaciones abiertas (A-01 `overall=PASS`, `H-A01-ISO-01`, bindings durables; A-05 liquidez PIT; A-10 evidencia no sólo fixture si aplica).
4. Mantener `0/65` como cifra oficial hasta que las fichas válidas digan lo contrario.

---

## 2. Ola 1 — Datos, identidad y auditorías

**Requisitos:** A-01, A-02, A-03, A-05 (parcial), A-07, A-09, A-10. **Bloqueados por Gate 0:** A-04, A-06, A-08 (dejar consumo PIT fail-closed y fixtures etiquetados; no simular PASS).

### Trabajo ejecutable

1. **Cierre de candidatos Ola 1** (A-02, A-07, A-09; después A-01/A-03/A-10): ejecutar `pytest` focalizado + CLI de auditoría + verificación independiente + ficha conforme al protocolo. No modificar campañas previas; crear `validation_campaigns/auto-wave1-cierre-2026-12-28/` (o fecha de ejecución).
2. **Contrato común de calidad (A-02/A-09):** extender `data_quality_contract.py` al payload de decisión/journal/API/UI para que cada decisión lleve disponible/faltante/obsoleto/no medido, versión y hash; pruebas de `0 ≠ null ≠ unknown ≠ not_measured`; bloqueo de aperturas y no bloqueo de salidas protectoras por calidad.
3. **A-03/A-05/A-07/A-10:** completar `auto_data_integrity_audit.py` (OHLCV duplicados/ausentes/futuras/corruptas, frescura, calendario y liquidez PIT) en modo fixture etiquetado y `--db` read-only; retirar el fallback de sector/ADV actual en `opening_permission.py` y sustituirlo por lectura PIT fail-closed con fixture; ampliar tests de calendario/festivos/horarios y versión en `inputHash`.
4. **A-01:** cerrar `overall=PASS` en base aislada con fuente durable de bindings y cobertura transversal de las capas AUTO; resolver auditoría independiente de `H-A01-ISO-01`; no fusionar BBVA/SAN por ticker.
5. **A-04/A-06/A-08 (bloqueados):** mantener `sim_walk_pit_integrity_audit.py`/`dia_d_sim_pit_preflight.py` y el importador en modo sólo lectura; pruebas con fixtures etiquetados «no PIT» que no cuenten como evidencia Gate 0; no crear proveedor FX sintético que se declare real.

### Criterio de cierre

- Cada requisito «avanzable» tiene ficha válida con SHA, pruebas, adversaria, evidencia hasheada y verificador independiente; la matriz derivada refleja el cambio.
- Los 4 CLIs de auditoría son deterministas (mismo `evidenceHash` con solo variar `generatedAtUtc`), read-only (rechazan `--write`/`--migrate`) y fallan cerrados ante ambigüedad/identidad ausente.
- A-04/A-06/A-08 permanecen explícitamente bloqueados; Gate 0 sigue `BLOCKED` y `0` activaciones.

---

## 3. Ola 2 — Cartera v2, asignador y contabilidad

**Requisitos:** B-01…B-08, B-10. **Aparte:** B-09/D-06 (`portfolio_verdict`) se implementa como módulo y contrato numérico, con cierre condicionado a Gate 0 + campaña PAPER.

### Trabajo ejecutable

1. **Scripts de auditoría (crear en `apps/api-python/scripts/` con `_auto_audit_common.py`, salida JSON versionada, `evidenceHash`, read-only, exit 2 si no PASS):**
   - `auto_allocator_audit.py`: property-based de miles de secuencias; determinismo `Decimal`; empates/redondeo/liquidez/límites; coherencia `C_ref`/`D_t`/comprometido/reservas/exposición/histéresis; contabilidad independiente de fondo.
   - `auto_correlation_audit.py`: pares PIT, clústeres, límite de concentración y escenarios adversos (60 sesiones, mín. 40 observaciones, datos PIT de fixture).
   - `auto_sell_protection_audit.py`: protección obligatoria reduce-only exenta de mínimos/máximos discrecionales vs rebalanceo discrecional con bandas/hurdle; prioridad protección > conciliación > riesgo > salidas > entradas y contrato de alarma de máxima prioridad (B-05/B-06).
   - `auto_execution_reconciliation.py`: libro contable independiente del motor; `Equity = Cash + MarketValue(Positions)`; fills, costes, liquidaciones, reservas y pendientes sin doble contabilización; diferencias inexplicadas = 0 (B-07/G-03).
2. **Integración y persistencia:**
   - Cablear el gate de ventas en el worker AUTO y probar con worker real aislado (B-05/B-06).
   - Reconstrucción exacta tras reinicio y bloqueo de entradas si el estado no puede verificarse; completar con crash/reinicio en PG aislado y reconciliación (B-08).
   - **B-10:** sustituir `InMemoryMandateMutator` por persistencia durable en `portfolio_auto_feedback.py`/`auto_orchestrator_worker.py`/ruta `portfolio_auto_feedback.py`; renombrar/semantizar `OOS_SUPPORTED → dia_d_confirmed` hacia `dia_d_oos_supported` con migración compat, pruebas de no autoactivación y rollback; la política activa no cambia en silencio.
3. **B-09/D-06 (módulo separado):** crear `portfolio_verdict` independiente del veredicto por estrategia con contrato ADR-057 §10.4 (≥30 cerradas computables, ≥12 épocas, `n_eff≥12`, bootstrap por bloques, MDD≤20 %, PF≥1,25, consistencia ≥60 %); estados `robusta / en observación / no validada / refutada / pendiente de PAPER`; no reutilizar como confirmación de estrategia. Cierre real bloqueado hasta datos PIT/PAPER.

### Criterio de cierre

- Property-based y reconciliación independiente en verde con 0 discrepancias inexplicadas sobre fixtures y PG aislado; evidencia hasheada y verificador independiente por requisito.
- `dia_d_oos_supported` y persistencia durable de mandatos sin autoactivación; `activationAllowed=false`.
- Scripts CLI re-ejecutables y deterministas; ningún cierre de B-09/D-06 sin Gate 0/campaña real.

---

## 4. Ola 3 — Operativa autónoma, ciclo de vida y seguridad

**Requisitos:** C-01…C-06, G-01…G-08.

### Trabajo ejecutable

1. **FSM y ciclo de vida:** completar FSM de orden (rechazo, cancelación, reintento) y de posición (solo avance, transiciones prohibidas explícitas); `auto_worker_lifecycle_audit.py` con matrices exhaustivas y repetición de mensajes; C-02 extremo a extremo de entrada/reserva/pendiente/ejecución parcial/completa/rechazo/cancelación/reintento/protección/salida/stop/objetivo/rebalanceo/restricción.
2. **Concurrencia y durabilidad:** `auto_concurrency_stress.py` y `auto_chaos_recovery.py` sobre **PostgreSQL real aislado**; idempotencia durable de ciclos/fills/reservas/outbox; leases con fencing, exclusión mutua y claim de ciclo; reconstrucción tras hardkill/caída de servicio.
3. **Seguridad y gobernanza operativa:**
   - Kill-switch dual E2E operador + worker real + DB aislada (latch memoria + persistencia durable, congelación fail-closed, recuperación); runbook de incidentes.
   - `auto_side_effects_audit.py`: aislamiento de cuentas/auth/permisos y ausencia de escrituras fuera de ámbito en worker/CLI/IA.
   - `auto_policy_integrity_audit.py`: inventario ejecutable de invariantes por política/versión (IA/estrategia no modifican límites).
   - `auto_artifact_integrity.py`: cadena artefacto→decisión→motor, hashes y firma/verificación externa al productor.
   - G-06 salud/incidentes/alertas unificado (la UI de Centro de Control se concreta en Ola 6); G-07 agregador `auto_release_acceptance.py` y certificación de versión (se ejecuta al final, Ola 7); G-08 batería adversarial sin escrituras reales.
4. **Higiene previa obligatoria (F-01 de la auditoría 2026-12-28):** antes de ejecutar estrés/chaos/migraciones, aislar la base de tests (`BOLSA_TEST_DATABASE_URL`), guarda fail-closed contra `bolsa_v1` y detección de workers vivos.

### Criterio de cierre

- Todos los caminos de concurrency/chaos/lifecycle con evidencia reproducible en PG aislado, sin deadlocks ni consumo por stack vivo; runbook de recuperación.
- Audit de efectos secundarios y matriz de invariantes con 0 hallazgos críticos; doble kill-switch E2E fail-closed.
- Ningún script de release acceptance se declara PASS mientras Gate 0 siga `BLOCKED`.

---

## 5. Ola 4 — IA gobernada y mejora continua

**Requisitos:** E-01…E-08, F-01…F-05.

### Trabajo ejecutable

1. **Contratos formales de los 5 roles IA:** (1) diagnóstico de anomalías/calidad, (2) investigación de por qué una estrategia funciona/no, (3) generación de candidatos sin tocar estrategia activa, (4) evaluación comparativa contra activa/controles con validación temporal independiente, (5) gobierno/explicación con incertidumbre, autorización humana y explicación de rechazo.
2. **Paquete reproducible:** modelo, versión, prompt, entradas, salida y hash; proveedor desacoplado con fallback seguro y auditoría de llamadas (E-01).
3. **Batería adversaria:** intentos de cambiar límites, activar dinero real, crear órdenes, reescribir evidencia, usar futuro, autovalidarse y autopromocionarse, por API/worker/CLI; scripts `auto_ai_decision_audit.py`, `auto_ai_candidate_audit.py` y `auto_side_effects_audit.py`.
4. **Ciclo gobernado (E-08/F-01/F-03/F-05):** reutilizar la maquinaria ADR-059/059.2 (propuestas, ACK/veto/rollback con ancestro e integridad) sin crear bucle paralelo; F-02 mantener autorización humana explícita y `activationAllowed=false`; `improvementDemonstrated=false` mientras no haya campaña empírica válida. **Siguiente paso científico:** decisión humana sobre diseño experimental (Opción C registrada); no nueva campaña ni promoción automática.
5. **F-04:** runbook `AUTO_FAILURE_RECOVERY.md`, canary/despliegue controlado, monitorización, rollback y conservación de versión anterior con trazabilidad commit–versión–estrategia–política–artefacto.

### Criterio de cierre

- Contratos, paquetes reproducibles, auditorías CLI y batería adversaria en verde; 0 autopromociones/efectos laterales.
- E-05/E-08/F-01/F-03/F-05 tienen cierre real condicionado a Gate 0 y campaña PAPER/DÍA-D; no se declaran cerrados con fixtures.
- Ninguna IA modifica límites, evidencia, dinero real ni activa nada.

---

## 6. Ola 5 — Backtesting / DÍA-D integral

**Requisitos:** D-01…D-07; PR #132; ADR-055/056/057.

### Trabajo ejecutable

1. **Herramientas DÍA-D:** Walker DÍA-D, Sim Walk Modo A/B, Simular valor (`/auto/simular-valor`, `AutoSimularValorPage`); corregir gaps de UI (`exitReasonCodes`, claves de métricas de políticas); horizontes 1 año / 5 años / máximo certificado y gate de calidad de datos.
2. **Límites y reproducibilidad:** levantar límites del Sim Walk por run (260 días, 64 símbolos, 800 barras) con estado continuo, `C_ref` único, checkpoints con `inputHash` y snapshots inmutables; reproducibilidad determinista y paquete de entradas/versiones/hashes.
3. **Datos y contabilidad:** universo y sector PIT (bloqueado por Gate 0), costes declarados, acciones corporativas y FX PIT; scripts ausentes `sim_walk_accounting_reconciliation.py` y `sim_walk_strategy_competition_audit.py`; reconciliación contable del libro virtual (MTM, costes, FIFO, reservas).
4. **Auditorías y replay:** `auto_decision_replay.py` (decisión/entradas/versiones/hash reproducible), `auto_strategy_competition.py`, `auto_walk_forward_audit.py`, `auto_paper_evidence_audit.py`; D-03/D-05 con ventanas OOS no solapadas preregistradas (≥2 ventanas, ≥32 cerradas OOS, costes congelados) y benchmark/regímenes.
5. **D-04 campaña PAPER longitudinal:** ≥4 días naturales, ≥2 épocas de régimen, ≥32 ciclos medibles, `UNKNOWN != 0`, `NO CONFIRMED` siempre; D-01/D-02/D-04/D-05/D-06/D-07 cierre real condicionado a Gate 0 y aceptación funcional de PR #132 (acto separado).
6. **D-06/B-09 integración:** veredicto de cartera separado del de estrategia visible en evidencia/UI, nunca intercambiable.

### Criterio de cierre

- Reconciliación contable y reproducibilidad (`inputHash`/hash de evidencia) con 0 discrepancias; límites levantados con estado continuo demostrado.
- Campaña real PIT/PAPER completa solo cuando Gate 0 PASS y PR #132 aceptada; D-07 gates 0–5 con `PASS/FAIL/INCONCLUSIVE/NOT_RUN` explícitos y `auto_release_acceptance.py` al final (Ola 7).

---

## 7. Ola 6 — UI, accesibilidad y documentación

**Requisitos:** G-06, H-01…H-11.

### Trabajo ejecutable

1. **Mapa de 9 dominios sin duplicar paneles:** Centro de control, Cartera (exposición/riesgo/correlación/concentración/efectivo), Operativa (cadena oportunidad→evaluada→candidata→autorizada→orden→ejecutada→posición→cerrada→resultado y motivos), Inteligencia IA (hipótesis/evidencia/comparación/robustez/costes/riesgo/incertidumbre/estado/rechazo), Laboratorio, Rendimiento (P&L realizado/no realizado, costes, neto, DD, vol, exposición, win rate, expectancy, regímenes, sectores, benchmark, muestra e `INCONCLUSIVE`), Seguridad, Datos, Evidencias.
2. **Estudios (13 E2E skipped):** contrato backend `GET/POST /api/auto/estudios` (runs, `cancel`/`resume`, auth/aislamiento por owner, persistencia, OpenAPI/`schema.d.ts` regenerado) como trabajo separado aprobado; después des-ocultar pestaña y retirar `.skip`. No contar los skipped como PASS.
3. **Accesibilidad y verdad de UI (H-08/H-09):** WCAG 2.2 AA, responsive, lenguaje financiero, moneda visible, `0 ≠ ausencia`, vetos explicados, tablas filtrables/ordenables, gráficos con escalas/fechas/unidades; E2E real sin inyección (PostgreSQL + API + worker + web en entorno aislado) solo cuando Gate 0/campaña PAPER lo permitan (H-09 bloqueado).
4. **Documentación (H-10/H-11):** crear los 16 `AUTO_*.md` (hoy 0/16) sin duplicar ADRs ni `ARCHITECTURE.md`; trazabilidad por cambio (ADR, migración, regresión, evidencia reproducible, estado, changelog, rollback, relación commit–versión–estrategia–política–artefacto); runbooks de rollback. La Ayuda in-app ya dispone de 17 secciones sincronizadas a 2026-12-28 (ver auditoría).

### Criterio de cierre

- Mapa de dominios implementado sin paneles duplicados; estados reales sin mocks en pantallas certificadas; checklist WCAG 2.2 AA con evidencia, no declaración global por tests unitarios.
- 16 documentos `AUTO_*.md` completos y enlazados; 0 enlaces rotos; H-09 y H-03/H-06 con datos reales solo tras Gate 0.

---

## 8. Ola 7 — Gate 0 y activación gobernada (BLOQUEADA)

**No se abre mientras Gate 0 siga `BLOCKED`.** Condiciones de desbloqueo:

1. **Fuente sectorial histórica PIT (Ruta A):** artefacto externo verificable con recepción real `<= t0=2026-11-02`, cobertura **81/81**, procedencia, versión, hash SHA-256, mapping a IDs canónicos y verificación independiente; nunca catálogo actual, Yahoo/XTB live, backups locales, filas sintéticas ni retrofechar `retrieved_at`. Ruta B no autorizada.
2. **Causalidad completa:** resolver que `dia_d_sector_pit_gate0_analyze.py` invoque causalidad con `--pack <pack.json> --decision-day <D>` (hoy sin `--pack` deja `G0-PIT-09=NOT_RUN` y el manifest no puede ser PASS). Pre-validar cronología y usar `--dry-run` antes de cualquier importación aprobada.
3. **Identidades:** confirmación documental externa de `BBVA` NYQ y `SAN.PA`; no fusionar por ticker ni alterar hashes históricos.
4. **Requisitos condicionados:** completar A-04/A-06/A-08 y campaña PAPER/DÍA-D real (≥4 días, ≥2 regímenes, ≥32 ciclos, `UNKNOWN != 0`), walk-forward y `portfolio_verdict`; evidencias de todas las olas anteriores.
5. **Certificación:** `auto_release_acceptance.py` aggregando D-07 gates 0–5, `AUTO_RELEASE_CERTIFICATION.md` y dictamen separado por requisito; verificación independiente; distinguir aceptación técnica, operativa y autorización.
6. **Decisión humana expresa:** solo tras superar todo lo anterior y con aprobación explícita separada se podrá considerar activar AUTO/PAPER en **dinero virtual**. `activationAllowed` sigue `false` por defecto; dinero real/LIVE queda fuera de este plan.

---

## 9. Orden inmediato recomendado (siguientes pasos)

| Orden | Acción | Dependencia | Resultado esperado |
| ---: | --- | --- | --- |
| 1 | **P0 aislamiento de tests PG (F-01)**: base de test dedicada + guarda fail-closed contra base compartida + no ejecutar DDL con stack vivo; documentar `test:py:isolated` | Ninguna | `pnpm test:py` reproducible sin deadlocks; protege `bolsa_v1` local |
| 2 | **Campaña de re-baseline `auto-rebaseline-2026-12-28`** y cierre formal de candidatos Ola 1 con verificador independiente (A-01/A-02/A-03/A-07/A-09/A-10; A-05 tras quitar fallback) | 1 | Matriz derivada actualizada sin tocar matriz histórica; 0 activaciones |
| 3 | **Ola 2**: `auto_allocator_audit.py`, `auto_correlation_audit.py`, `auto_sell_protection_audit.py`, `auto_execution_reconciliation.py`; B-05/B-06/B-07/B-08; B-10 semántica `dia_d_oos_supported` + persistencia durable; B-09/D-06 `portfolio_verdict` separado | 2 | Ola 2 con evidencia hasheada y verificador independiente |
| 4 | Olas 3 → 4 → 5 → 6 en orden; Ola 7 solo tras Gate 0 | Anteriores | Requisitos 65/65 con ficha válida, sin activar nada hasta decisión humana |

**Scripts/artefactos a crear (referencia del plan):** Ola 2: `auto_allocator_audit.py`, `auto_correlation_audit.py`, `auto_sell_protection_audit.py`, `auto_execution_reconciliation.py`; Ola 3: `auto_worker_lifecycle_audit.py`, `auto_concurrency_stress.py`, `auto_chaos_recovery.py`, `auto_policy_integrity_audit.py`, `auto_artifact_integrity.py`; Ola 4: `auto_ai_decision_audit.py`, `auto_ai_candidate_audit.py`, `auto_side_effects_audit.py`; Ola 5: `sim_walk_accounting_reconciliation.py`, `sim_walk_strategy_competition_audit.py`, `auto_decision_replay.py`, `auto_strategy_competition.py`, `auto_walk_forward_audit.py`, `auto_paper_evidence_audit.py`; Ola 7: `auto_release_acceptance.py`; Ola 6: 16 documentos `AUTO_*.md`. Los 4 CLIs de la Ola 1 ya existen en `apps/api-python/scripts/` (pendientes de cierre formal).

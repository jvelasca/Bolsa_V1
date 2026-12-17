# Auditoría de brecha AUTO — clasificación 1–4 y plan de dependencias

- **Fecha:** 2026-12-16 (UTC `2026-12-16T13:35:42Z`)
- **Campaña de evidencia:** `auto-gap-2026-12-16` (carpeta nueva; no se modifica la evidencia sellada de `auto-rev-2026-12-16-001` ni `-002`).
- **Naturaleza:** auditoría de brecha estrictamente read-only y documental sobre la matriz maestra y la adjudicación de la campaña 002. **No ejecuta pruebas, no repite T01–T18, no toca código, configuración, migraciones, ramas, PR #132 ni bases de datos.**
- **Entradas:** [`auditoria-maestra-auto-2026-12-16.md`](./auditoria-maestra-auto-2026-12-16.md), [`protocolo-revision-aceptacion-auto-2026-12-16.md`](./protocolo-revision-aceptacion-auto-2026-12-16.md), [`plan-certificacion-fuente-sectorial-historica-2026-12-16.md`](./plan-certificacion-fuente-sectorial-historica-2026-12-16.md) y [`validation_campaigns/auto-rev-2026-12-16-002/`](../../validation_campaigns/auto-rev-2026-12-16-002/).
- **Evidencia legible por máquina:** [`validation_campaigns/auto-gap-2026-12-16/checks/REQUIREMENTS-BREACH-CLASSIFICATION.json`](../../validation_campaigns/auto-gap-2026-12-16/checks/REQUIREMENTS-BREACH-CLASSIFICATION.json) y [`baseline.json`](../../validation_campaigns/auto-gap-2026-12-16/baseline.json).

---

## 1. Punto de partida y línea base

### 1.1 Atribución y sujeto auditado

| Sujeto | Referencia | SHA | Uso en esta auditoría |
| --- | --- | --- | --- |
| `main` | línea sellada `v2.88.247-beta` | `04796120dc9148faea3963c9b0f295ce0d3a6d8b` | Solo referencia de atribución; no acredita AUTO integral. |
| Árbol local | `feat/dia-d-por-valor-simulador` | `28b5bea4b6185249f01a9ef03c2ea23d95ffb85a` | Sujeto auditado; los resultados no se atribuyen a `main` ni a la PR #132. |
| PR #132 | `feat/dia-d-por-valor-simulador-funcional` | `41532bd1d48a99bd4ac3d5a82ebadc8826f12094` | No aprobada; solo se atribuye a sus 18 ficheros frente a `main`. |

- **Árbol sucio:** `dirty=true`. Ficheros rastreados modificados: `11`. Documentos no rastreados declarados antes de esta auditoría: `3` (`docs/engineering/auditoria-maestra-auto-2026-12-16.md`, `docs/engineering/plan-certificacion-fuente-sectorial-historica-2026-12-16.md`, `docs/engineering/protocolo-revision-aceptacion-auto-2026-12-16.md`). Se excluyen de `dirtyDiffHash` `validation_campaigns/`, cachés y artefactos generados.
- **`dirtyDiffHash` actual (capturado antes de crear esta carpeta):** `sha256:f9a8de5f3276d23488801d0607a5571496e06589f429bcf79221c55e266fa2d7`.
- **Reproducción del `dirtyDiffHash` de la campaña 002:** `166aa8cabb452f286119e457234ccb68559bf20763257aa832e60f32f293095a` — coincide con el registrado (`166aa8cabb452f286119e457234ccb68559bf20763257aa832e60f32f293095a`): **sí**. La diferencia con el hash actual se debe a que la auditoría maestra se amplió después con la sección 12 y a la incorporación del plan sectorial; no se reescribió la evidencia 002.

### 1.2 Integridad de artefactos históricos (comprobada, no modificada)

| Artefacto / conjunto | Comprobación | Resultado |
| --- | --- | --- |
| `operability_runs/gate0-source-acquisition-2026-12-16/universe.json` | SHA-256 frente a `universe.sha256` (`c4690607d65c59e33c473f42ebeda9dba3f9e9b47053d09935001670aa5c856c`) | **MATCH** |
| `operability_runs/gate0-source-acquisition-2026-12-16/pilot.json` | SHA-256 frente a `pilot.sha256` (`c4c25bba69ef82c9be4de4604389e756a1cc7257e57f76b4ee683b054d22d73f`) | **MATCH** |
| `operability_runs/gate0-audit-2026-12-15/preflight-estudio-pass1.json` | SHA-256 frente a `manifest.json` (`c35051e4e9466a04f8481da4609928b501c792698b4527b3dee12dc9d66554d1`) | **MATCH** |
| `operability_runs/gate0-audit-2026-12-15/*` (8 artefactos del manifiesto) | SHA-256 de cada artefacto frente a `manifest.json` | **8/8 MATCH** |
| Campaña `auto-rev-2026-12-16-001` | `hashes.sha256` y `evidence-manifest.json` | **80/80 MATCH**; manifiesto `79/79` |
| Campaña `auto-rev-2026-12-16-002` | `hashes.sha256` y `evidence-manifest.json` | **81/81 MATCH**; manifiesto `80/80` |

### 1.3 Observación documental BBVA conservada

La colisión de ticker `BBVA` mantiene ambos instrumentos separados por identidad y **no presupone equivalencia**:

| instrumentId | symbol / yahooSymbol | exchange / venue | `mappingBlockedPendingIdentityConfirmation` |
| --- | --- | --- | --- |
| `cmvqgdwcw0001xn4gctx3pvn0` | `BBVA` / `BBVA.MC` | `BME` / `BME` | `false` |
| `fe401049c989432dbae2ec3bd` | `BBVA` / `BBVA` | `NYQ` / `UNKNOWN_OR_US_LISTING` | `true` |

El instrumento `NYQ` (`fe401049c989432dbae2ec3bd`) permanece bloqueado a la espera de confirmación externa de identidad; `BBVA.MC` (`cmvqgdwcw0001xn4gctx3pvn0`) no tiene ese bloqueo. Es una precisión documental que no altera los artefactos históricos ni sus hashes y no cambia el `NO_GO` de Ruta A ni el estado `BLOCKED` de Gate 0.

### 1.4 Estado que se conserva

| Elemento | Estado |
| --- | --- |
| AUTO autónomo | No aceptado |
| Gate 0 PIT histórico | **BLOCKED** |
| Ruta A / Ruta B | APROBADA (recepcion real verificable <= 2026-11-02; sin retrofechar retrieved_at) / NO AUTORIZADA |
| Campaña 001 / campaña 002 | FAIL historico (sin cambios) / BLOCKED (sin cambios) |
| Requisitos cerrados | **0/65** |
| Scripts AUTO propuestos / documentos `AUTO_*.md` | 0/21 / 0/16 |
| PR #132 | **NO APROBADA** |
| Activación AUTO/PAPER / dinero real | NO AUTORIZADA / NO AUTORIZADO |
| Workers | **OFF** |
| Cambios de código derivados de esta auditoría | Ninguno |

---

## 2. Resumen ejecutivo

**Conclusión:** la auditoría de brecha clasifica los 65 requisitos sin modificar ningún estado ni dictamen. El reparto es: **0 en Grupo 1**, **18 en Grupo 2**, **42 en Grupo 3** y **5 en Grupo 4**. Ningún requisito está `CERRADO`; Gate 0 PIT histórico sigue siendo el bloqueo científico principal y **18 requisitos tienen el cierre bloqueado por Gate 0**.

| Grupo | Significado | Requisitos |
| --- | --- | --- |
| **1** | Implementado y demostrado | **0** |
| **2** | Implementado, pero insuficientemente probado | **18** |
| **3** | Parcialmente implementado | **42** |
| **4** | No implementado o bloqueado por dependencia externa | **5** |

### 2.1 Distribución por bloque

| Bloque | Total | Grupo 1 | Grupo 2 | Grupo 3 | Grupo 4 | Cierre bloqueado por Gate 0 |
| --- | --- | --- | --- | --- | --- | --- |
| A — Datos, identidad y PIT | 10 | 0 | 1 | 9 | 0 | 4 |
| B — Capital, asignador, correlación, rebalanceo, ventas y contabilidad | 10 | 0 | 6 | 3 | 1 | 1 |
| C — Operativa, ciclo de vida, persistencia y autonomía | 6 | 0 | 3 | 3 | 0 | 0 |
| D — Evaluación PAPER, DÍA-D y walk-forward | 7 | 0 | 2 | 4 | 1 | 6 |
| E — IA integrada y cinco funciones | 8 | 0 | 2 | 6 | 0 | 2 |
| F — Mejora continua, estrategias, promoción y rollback | 5 | 0 | 2 | 2 | 1 | 3 |
| G — Supervisión, seguridad, auditoría y recuperación | 8 | 0 | 2 | 6 | 0 | 1 |
| H — UI, accesibilidad y documentación | 11 | 0 | 0 | 9 | 2 | 1 |
| **Total** | **65** | **0** | **18** | **42** | **5** | **18** |

### 2.2 Relación con Gate 0 y con la evidencia real

| Impacto de Gate 0 | Significado | Requisitos |
| --- | --- | --- |
| `bloquea-cierre` | El criterio exige Gate 0 PASS o campaña real PIT/PAPER; no puede cerrarse mientras Gate 0 siga `BLOCKED` (protocolo §6.5). | **18** |
| `condiciona-validacion-real` | El mecanismo puede avanzar con fixtures sintéticos etiquetados o BD aislada, pero la validación real queda condicionada por Gate 0. | **16** |
| `sin-dependencia` | No requiere Gate 0 para su criterio de cierre. | **31** |

**Cierre bloqueado por Gate 0 (18):** `A-04`, `A-05`, `A-06`, `A-08`, `B-09`, `D-01`, `D-02`, `D-04`, `D-05`, `D-06`, `D-07`, `E-05`, `E-08`, `F-01`, `F-03`, `F-05`, `G-07`, `H-09`.

**Sin dependencia de Gate 0 (31):** `A-01`, `A-02`, `A-07`, `A-09`, `B-05`, `B-06`, `B-08`, `C-01`, `C-02`, `C-03`, `C-04`, `C-05`, `C-06`, `E-01`, `E-02`, `E-06`, `E-07`, `F-02`, `F-04`, `G-01`, `G-02`, `G-04`, `G-05`, `G-06`, `G-08`, `H-01`, `H-02`, `H-04`, `H-05`, `H-10`, `H-11`.

**Validación real condicionada (16):** `A-03`, `A-10`, `B-01`, `B-02`, `B-03`, `B-04`, `B-07`, `B-10`, `D-03`, `E-03`, `E-04`, `G-03`, `H-03`, `H-06`, `H-07`, `H-08`.

> La clasificación no autoriza implementar sin seguir el protocolo: todo cierre futuro exige SHA exacto + prueba reproducible + prueba adversaria específica + evidencia persistida/hasheada + ficha de cierre y verificador independiente.

---

## 3. Reglas de clasificación y de desambiguación

- **Grupo 1:** solo si se cumplen las seis condiciones de cierre del protocolo §3.2. En esta auditoría `0/65`; no se promociona ningún requisito.
- **Grupo 2:** estado `IMPLEMENTADO SIN CERTIFICAR*`, `BLOQUEADO para aceptación` (A-04 con implementación existente) o `EXISTE*` con certificación integral pendiente (`EXISTE`, `EXISTE como método`, `EXISTE como control`, `EXISTE / no certificada integralmente`, `EXISTE / parcialmente certificado`).
- **Grupo 3:** estado `PARCIAL*` (incluidas variantes `PARCIAL / limitado`, `PARCIAL / no aprobado`, `PARCIAL / controles implementados`, `PARCIAL / no certificado`, `PARCIAL / proceso no cerrado`) y `EXISTE / parcial` (H-01). Se añade A-01 (`EXISTE / no transversal`) por cobertura no transversal del requisito.
- **Grupo 4:** estado `AUSENTE*`: B-09, D-06, F-04, H-05, H-10. No se usa el Grupo 4 para requisitos con implementación parcial o existente aunque estén bloqueados; el bloqueo se registra como etiqueta secundaria (`gate0-pit`, `pr132`, `auditoria-cli`, etc.).
- **Desambiguación explícita:** A-04 tiene implementación real pero está bloqueado para aceptación por Gate 0 → Grupo 2 con etiqueta `gate0-pit`; su cierre sigue bloqueado (`bloquea-cierre`). A-01 tiene identidad en DÍA-D pero no transversal → Grupo 3 con `gate0-pit` como etiqueta de seguimiento.
- **Olas:** cada requisito se asigna a una ola de inicio de trabajo según dependencias técnicas; la ola 6 agrupa lo que exige datos reales/Gate 0 o certificación final. La asignación de ola no modifica prioridad de bloqueo ni autoriza código por sí sola.

---

## 4. Clasificación detallada por bloques

### 4.1 Bloque A — Datos, identidad y PIT (10 requisitos)

| ID | Requisito | Grupo | Estado actual | Brecha concreta (carencia) | Próximo paso / acción | Dependencia y etiquetas | Ola |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A-01 | Identidad canónica consistente en todos los subsistemas; casing, colisiones y ambigüedad fail-closed | **3** | EXISTE / no transversal | Falta auditoría CLI de identidad para todo AUTO (no solo DÍA-D); posibles fallbacks en catálogo/universo | Reutilizar/ampliar; crear envoltorio `auto_identity_audit.py`; A | Catálogo canónico y correspondencia entre OHLCV, sector PIT, trials, propuestas, bindings, fills y evidencias; Gate 0 G0-PIT-10/11 · etiquetas: auditoria-cli, gate0-mencionado | 1 |
| A-02 | Contrato común de calidad datos adjunto a cada decisión; distinguir 0, null, vacío, desconocido, no evaluado, no disponible | **3** | PARCIAL | No existe contrato único que acompañe toda decisión con datos disponibles, faltantes, obsoletos y versión | Nuevo contrato de calidad y payload de decisión; ampliar tests; `auto_data_integrity_audit.py` | Definición de campos/estados por decisión e integración en payload, journal, API y UI (A-09/H-08) · etiquetas: auditoria-cli | 1 |
| A-03 | OHLCV íntegro: duplicados, ausentes, futuras y corruptas | **3** | PARCIAL | Sin auditoría integral OHLCV/frescura/corrupción ni contrato de rechazo unificado | Reutilizar tests; ampliar y crear `auto_data_integrity_audit.py` | Ingesta OHLCV versionada y calendario de sesiones (A-07); Gate 0 G0-PIT-06/07/09 · etiquetas: auditoria-cli, gate0-mencionado | 1 |
| A-04 | PIT de sectores con procedencia, versión, `retrieved_at`, unicidad `(instrument_id, as_of)` y sin backdating | **2** | BLOQUEADO para aceptación | Cobertura histórica verificable ausente; `opening_permission.py` aun usa sector/ADV actuales del catálogo como fallback; orquestador Gate 0 no puede producir PASS con invocación actual | No añadir complejidad de captura; resolver fuente histórica PIT y consumo PIT en apertura; ampliar preflight; mantener Gate 0 bloqueado hasta evidencia | Fuente histórica externa verificable con `retrieved_at <= t0=2026-11-02`, procedencia válida y cobertura 81/81 LISTA ESTUDIO; Gate 0 · etiquetas: gate0-pit, pr132, gate0-mencionado | 6 |
| A-05 | Liquidez ADV20 con sesiones válidas anteriores a la decisión; moneda coherente | **3** | PARCIAL | Fallback a ADV actual en `opening_permission.py`; divisas mixtas y FX histórico no resueltos de forma integral | Sustituir fallback por lectura PIT fail-closed; ampliar pruebas de liquidez y moneda | OHLCV PIT y calendario (A-03/A-07); FX PIT (A-08) para divisas mixtas · etiquetas: gate0-pit, gate0-mencionado | 1 |
| A-06 | Universo histórico reproducible (altas, bajas, exclusiones, supervivencia) | **3** | PARCIAL | Sector y fecha de alta/baja declarados aproximados; sin versión/hash de universo por decisión | Ampliar catálogo PIT y sellar manifiesto de universo por corrida | Identidades históricas estables, fechas verificables de alta/baja y eventos corporativos; Gate 0 G0-PIT-10/11 · etiquetas: gate0-pit, gate0-mencionado | 6 |
| A-07 | Calendario de sesiones y festivos por mercado | **3** | PARCIAL | Falta verificar cobertura de festivos/cambios de horario/cierres y versión de calendario en cada artefacto | Ampliar tests y manifiesto de calendario en `inputHash` | Fuente de calendario por mercado y zona horaria; manifiesto de datos de corrida | 1 |
| A-08 | Normalización de divisa y conversión PIT verificable | **3** | PARCIAL / limitado | No existe proveedor de tipo histórico PIT ni auditoría de conversión por fecha | Nuevo proveedor FX PIT fail-closed; pruebas con EUR/USD y fechas D | Proveedor histórico de tipos FX fechado PIT (hoy inexistente); Gate 0 G0-PIT-08 · etiquetas: gate0-pit, gate0-mencionado | 6 |
| A-09 | Frescura y calidad diferenciadas; dato inexistente, obsoleto y no medido | **3** | PARCIAL | Sin política única de caducidad y severidad compartida entre decisión, API y UI | Ampliar contrato de calidad; pruebas UI/API de 0 vs null vs desconocido | Contrato común A-02 y estados UI (H-04/H-08); datos versionados | 1 |
| A-10 | T01–T03 y scripts `auto_data_integrity_audit.py`, `auto_identity_audit.py`, `auto_lookahead_audit.py`, `auto_indicator_audit.py` | **3** | PARCIAL | Los 4 scripts propuestos no existen con ese nombre; la auditoría de indicadores no tiene CLI independiente | Reutilizar `sim_walk_identity_audit`/`sim_walk_causality_audit` como base y crear los CLI restantes con JSON reproducible | Reutilización de fixtures/golden; contrato común de auditoría JSON versionado; datos PIT para perfil real · etiquetas: auditoria-cli | 1 |
### 4.2 Bloque B — Capital, asignador, correlación, rebalanceo, ventas y contabilidad (10 requisitos)

| ID | Requisito | Grupo | Estado actual | Brecha concreta (carencia) | Próximo paso / acción | Dependencia y etiquetas | Ola |
| --- | --- | --- | --- | --- | --- | --- | --- |
| B-01 | Capital de referencia `C_ref`, capital disponible `D_t`, comprometido, reservas, exposición total/por instrumento, límites diarios/semanales, histéresis | **2** | IMPLEMENTADO SIN CERTIFICAR (solo local) | Sin campaña property-based de miles de secuencias; sin contabilidad independiente; sin CLI `auto_allocator_audit.py` | Reutilizar cartera v2; añadir pruebas de propiedad/contabilidad y auditoría CLI | Política de cartera v2 congelada/versionada (ADR-057); datos de mercado/sector PIT; contabilidad independiente B-07 · etiquetas: auditoria-cli, pruebas-propiedad, contabilidad-independiente | 2 |
| B-02 | Asignador determinista proporcional en `Decimal`, prioridad, exposición y riesgo agregado | **2** | IMPLEMENTADO SIN CERTIFICAR (solo local) | Sin property-based ni verificación independiente del reparto; sin auditoría CLI | Reutilizar; ampliar tests de propiedad, empates, redondeo, liquidez y límites | Snapshot/política congelados, datos PIT y correlación B-03; normalización (`normalizationId/Version/specHash`); liquidez/riesgo medibles · etiquetas: auditoria-cli, pruebas-propiedad | 2 |
| B-03 | Correlación PIT por pares, clústeres y límite de concentración | **2** | IMPLEMENTADO SIN CERTIFICAR (solo local) | Faltan escenarios adversos de correlación/concentración y CLI `auto_correlation_audit.py` | Ampliar escenarios sintéticos y crear auditoría CLI | Series de retorno total PIT suficientes (60 sesiones, mín. 40 observaciones), universo/sector PIT y posiciones; política congelada · etiquetas: auditoria-cli | 2 |
| B-04 | Rebalanceo económico con costes, bandas e histéresis; rotación con hurdle | **2** | IMPLEMENTADO SIN CERTIFICAR (solo local) | Cobertura insuficiente de costes reales, rotación, histéresis y carreras con protección; sin CLI | Ampliar pruebas de rebalanceo/rotación y auditoría de ventas | Costes declarados (`REFERENCE_COSTS`/reales), pesos objetivo, posiciones y valoración PIT; B-02/B-03/B-05 · etiquetas: auditoria-cli | 2 |
| B-05 | Gate de ventas en dos categorías: protección obligatoria (reduce-only, exenta de mínimos/máximos discrecionales) vs rebalanceo discrecional (sujeto a límites, bandas y hurdle) | **2** | IMPLEMENTADO SIN CERTIFICAR | Sin auditoría CLI `auto_sell_protection_audit.py`; falta prueba integral con worker real y alarma de protección no bloqueada | Reutilizar gate; ampliar integración worker real y crear auditoría CLI | Cableado productivo en worker AUTO; allowlist de categorías/reason codes; worker real aislado · etiquetas: auditoria-cli | 2 |
| B-06 | Prioridad de seguridad: protección > conciliación > riesgo > salidas > entradas | **3** | PARCIAL | No consta contrato de alarma de máxima prioridad ni auditoría que demuestre que una incidencia de protección no queda oculta por bloqueo de entradas | Ampliar contrato de incidencia/alarma y pruebas integradas | Contrato de incidencia/alarma de máxima prioridad y worker real; B-05/B-07 | 2 |
| B-07 | Contabilidad independiente: `Equity = Cash + MarketValue(Positions)` con reservas y pendientes definidos sin doble contabilización | **3** | PARCIAL | No existe libro contable independiente del motor ni auditoría CLI que compare fills, costes, cash y posiciones con diferencias inexplicadas | Nuevo reconciliador independiente; ampliar pruebas de propiedad y `auto_execution_reconciliation.py` | Fills, costes, liquidaciones, reservas y precios/marks PIT; `pnlPolicy` (ADR-051); referencia que no importe la contabilidad del motor · etiquetas: auditoria-cli, pruebas-propiedad, contabilidad-independiente | 2 |
| B-08 | Reconstrucción exacta tras reinicio y bloqueo de entradas si el estado no puede verificarse | **2** | IMPLEMENTADO SIN CERTIFICAR | Falta certificación integrada de reinicios junto con contabilidad independiente | Reutilizar; combinar con pruebas de crash/reconciliación | Persistencia durable (leases/outbox/checkpoints), B-07 y pruebas de crash/reinicio en PG real aislado · etiquetas: contabilidad-independiente | 2 |
| B-09 | Veredicto de cartera propio (robusta, en observación, no validada, refutada, pendiente de PAPER) separado del veredicto por estrategia | **4** | AUSENTE | Sin implementación ni muestras certificadas; independencia estadística y épocas no implementadas en producto | Nuevo módulo y pruebas; no autoriza dinero real ni PAPER confirmado | Contrato numérico §10.4 (≥30 cerradas computables, ≥12 épocas, n_eff≥12, bootstrap por bloques, MDD≤20 %, PF≥1,25, consistencia 60 %); Gate 0 y campaña PAPER · etiquetas: gate0-pit, auditoria-cli, verificacion-externa, campana-real, gate0-mencionado | 6 |
| B-10 | Feedback de cartera hacia política y estrategia (circuito separado) | **3** | PARCIAL | Renombrar semántica `OOS_SUPPORTED -> dia_d_confirmed` a `dia_d_oos_supported`; rotación durable de mandatos pendiente (no solo memoria); no altera política activa en silencio | Ampliar con persistencia durable, pruebas de no autoactivación y veredicto separado | Persistencia durable de mandatos (sustituir `InMemoryMandateMutator`); semántica `dia_d_oos_supported`; evidencia DÍA-D/PAPER | 2 |
### 4.3 Bloque C — Operativa, ciclo de vida, persistencia y autonomía (6 requisitos)

| ID | Requisito | Grupo | Estado actual | Brecha concreta (carencia) | Próximo paso / acción | Dependencia y etiquetas | Ola |
| --- | --- | --- | --- | --- | --- | --- | --- |
| C-01 | Máquina de estados formal de posición, solo avance, transiciones prohibidas explícitas | **2** | EXISTE / no certificada integralmente | Falta FSM de orden completa (rechazo, cancelación, reintento) y auditoría exhaustiva de transiciones prohibidas/repetición de mensajes | Reutilizar escalera; ampliar FSM y pruebas; crear `auto_worker_lifecycle_audit.py` | Contrato de eventos/lifecycle y outbox; datos de fills/posiciones; extensión a FSM de orden · etiquetas: auditoria-cli | 3 |
| C-02 | Entrada y reserva, orden pendiente, ejecución completa/parcial, rechazo, cancelación, reintento, protección, salida discrecional, stop/objetivo, rebalanceo, cierre por restricción | **3** | PARCIAL | Sin auditoría integrada del ciclo completo; algunos caminos de cancelación/rechazo/reintento sin verificación de extremo a extremo | Reutilizar; ampliar matrices y crear auditoría de lifecycle | FSM y stores durables C-01/C-03; worker real aislado; datos PIT y política congelada; eventos outbox | 3 |
| C-03 | Idempotencia durable de ciclos, fills, reservas y outbox; sin duplicación por reintentos | **2** | IMPLEMENTADO SIN CERTIFICAR | Sin prueba de caos/concurrencia unificada ni auditoría CLI; los tests destructivos requieren base aislada | Reutilizar y crear `auto_concurrency_stress.py`/`auto_chaos_recovery.py` sobre base aislada | PostgreSQL real aislado; reloj/ciclos y fencing; pruebas destructivas en BD dedicada · etiquetas: auditoria-cli | 3 |
| C-04 | Concurrencia de workers, lease con fencing, exclusión mutua y claim de ciclo | **2** | IMPLEMENTADO SIN CERTIFICAR | Sin script de stress/carreras; falta evidencia de todos los caminos de fencing bajo caída | Extraer y ampliar stress en BD aislada; crear script | PostgreSQL real aislado; diseño de leases/attempt; C-03 · etiquetas: auditoria-cli | 3 |
| C-05 | Recuperación tras crash, hardkill, reinicio cruzado y fallo de servicio | **3** | PARCIAL | Sin chaos de servicios caídos alternos, sin auditoría CLI y sin runbook; fallos de servicio no certificados de extremo a extremo | Reutilizar suites; crear `auto_chaos_recovery.py` y runbook en Fase H | Stores durables/outbox/reconciliación; C-03/C-04; entorno aislado; `auto_chaos_recovery.py`; runbook F-04/H-10/H-11 · etiquetas: auditoria-cli | 3 |
| C-06 | Conciliación de órdenes, posiciones y estados; prioridad de protección y alarma máxima | **3** | PARCIAL | Falta reconciliación independiente y prueba de que una incidencia crítica de protección no queda supeditada a bloqueo de entradas | Ampliar integración worker real y pruebas adversariales de protección | B-07 contabilidad independiente; worker real; contrato de alarma B-06; datos de órdenes/posiciones · etiquetas: auditoria-cli, contabilidad-independiente | 3 |
### 4.4 Bloque D — Evaluación PAPER, DÍA-D y walk-forward (7 requisitos)

| ID | Requisito | Grupo | Estado actual | Brecha concreta (carencia) | Próximo paso / acción | Dependencia y etiquetas | Ola |
| --- | --- | --- | --- | --- | --- | --- | --- |
| D-01 | Certificación del método DÍA-D as-run (8 condiciones) y de cohorte | **2** | EXISTE como método | No hay artefacto de corrida real aprobado; el propio método advierte que un productor podría reescribir artefacto y hashes coherentes sin firma externa | Reutilizar; añadir firma/verificación externa y evidencia de corrida real | Artefacto de corrida real con datos PIT y estado durable; Gate 0; firma/verificación externa (hoy ausente) · etiquetas: gate0-pit, verificacion-externa, gate0-mencionado | 6 |
| D-02 | DÍA-D Sim Walk Modo A (política congelada) y Modo B (reselección PIT con pool LAB), libro virtual MTM, costes | **3** | PARCIAL / no aprobado | PR #132 NO APROBADA; Gate 0 bloquea datos PIT reales; `sim_walk_accounting_reconciliation.py` y `sim_walk_strategy_competition_audit.py` referenciados en matriz no existen; Modo B/Mode A sin E2E worker real sin inyecciones | Esperar Gate 0; completar campaña real y auditorías faltantes | Gate 0 PIT real; aceptación funcional PR #132; E2E con worker real sin inyecciones; scripts de reconciliación/competencia ausentes; campaña A/B · etiquetas: gate0-pit, pr132, campana-real, gate0-mencionado | 6 |
| D-03 | Replay histórico de decisiones AUTO reproducible con entradas, versiones y hash | **3** | PARCIAL | No existe `auto_decision_replay.py` para el motor activo ni extractor único de decisión/entradas/versiones; sin prueba de reproducción continua en CI | Ampliar base DÍA-D; crear replay de decisiones AUTO con paquete de evidencia | Paquete/extractor único de decisión, entradas, versiones y hashes; artefactos del motor AUTO activo; Gate 0 para datos reales · etiquetas: auditoria-cli, gate0-mencionado | 6 |
| D-04 | Evidencia PAPER longitudinal y campaña: ≥4 días naturales, ≥2 épocas de régimen, ≥32 ciclos medibles, `UNKNOWN != 0` | **2** | IMPLEMENTADO SIN CERTIFICAR | No consta campaña completa certificada; AUTO/PAPER sin activación; evidencia actual limitada a ciclos/R y no a cartera autónoma completa | Reutilizar `auto_evidence_*`; ampliar a campaña AUTO y crear `auto_paper_evidence_audit.py` | AUTO/PAPER solo en campaña aislada; Gate 0; ciclos durables con auditoría operativa y worker E2E; driver snapshot ADR-046 · etiquetas: gate0-pit, auditoria-cli, campana-real, gate0-mencionado | 6 |
| D-05 | Competición de estrategias y walk-forward con validación temporal independiente, regímenes y benchmark | **3** | PARCIAL | Sin CLI `auto_strategy_competition.py` ni `auto_walk_forward_audit.py`; Gate 0 impide cerrar muestras y cohortes; faltan épocas no solapadas/veredicto de cartera | Reutilizar sim walk/lab pool; crear scripts de auditoría y campaña independiente | Gate 0 desbloqueado y muestras PIT; ventanas OOS no solapadas preregistradas (≥2 ventanas, ≥32 cerradas OOS, costes congelados); B-09 · etiquetas: gate0-pit, auditoria-cli, gate0-mencionado | 6 |
| D-06 | Separación entre veredicto por estrategia y veredicto de cartera | **4** | AUSENTE | No existe `portfolio_verdict` ni integración con evidencia/PAPER | Nuevo módulo y pruebas; no intercambiable con confirmación de estrategia | B-09, D-01, D-04 y D-05; contratos visibles en evidencia y UI · etiquetas: gate0-pit, verificacion-externa | 6 |
| D-07 | Gates de aceptación DÍA-D 0–5 con reglas FAIL/INCONCLUSIVE/NOT_RUN/PASS | **3** | PARCIAL | Sin agregador ejecutable `auto_release_acceptance.py`; Gate 0 y aceptación PR #132 pendientes | Implementar script agregador en Fase H; mantener bloqueo | Gate 0 PASS (hoy BLOQUEADO), implementación del Campaign Runner y scripts de auditoría pendientes; evidencia por gate · etiquetas: gate0-pit, pr132, auditoria-cli, gate0-mencionado | 6 |
### 4.5 Bloque E — IA integrada y cinco funciones (8 requisitos)

| ID | Requisito | Grupo | Estado actual | Brecha concreta (carencia) | Próximo paso / acción | Dependencia y etiquetas | Ola |
| --- | --- | --- | --- | --- | --- | --- | --- |
| E-01 | Proveedor IA desacoplado, fallback seguro y auditoría de llamadas | **2** | EXISTE | Proveedor live opcional; no garantía de reproducibilidad determinista de salida del modelo; sin firma externa de recomendación | Reutilizar; añadir paquete reproducible (modelo, versión, prompt, entradas, salida, hash) y auditoría CLI | Contrato de proveedor/modelo; entradas/salidas del proxy; política de secretos; E-07 · etiquetas: auditoria-cli, verificacion-externa | 4 |
| E-02 | IA 1 · Diagnóstico de anomalías, datos incompletos, degradación y errores | **3** | PARCIAL | No existe función/rol IA formal separado con contrato de salida, evidencia y revisión adversarial | Definir contrato de rol diagnóstico; ampliar `bolsa_ai` y UI | Contrato formal de rol diagnóstico, evidencia sellada y revisión adversaria; E-01/E-07; datos PIT/estado operativo | 4 |
| E-03 | IA 2 · Investigación de por qué una estrategia funciona o deja de funcionar | **3** | PARCIAL | Sin salida IA de investigación reproducible ligada a datos PIT y a versión de estrategia; sin auditoría propia | Formalizar rol de investigación sobre evidencia sellada; pruebas con datos incompletos/contradictorios | Evidencia sellada con datos PIT, versiones de estrategia y resultados DÍA-D; E-01/E-07; Gate 0 para datos reales · etiquetas: gate0-mencionado | 4 |
| E-04 | IA 3 · Generación de candidatos sin modificar la estrategia activa | **2** | IMPLEMENTADO SIN CERTIFICAR | Sin evaluación adversarial completa de candidatos; sin CLI `auto_ai_candidate_audit.py` | Reutilizar schema/enum; crear auditoría de candidatos y benchmark adversarial | Schema/enum cerrado y validación determinista; E-07; catálogo de indicadores/estrategias; evidencia de soporte · etiquetas: auditoria-cli | 4 |
| E-05 | IA 4 · Evaluación comparativa de candidatos contra activa y controles bajo validación temporal independiente | **3** | PARCIAL | Falta ejecución automatizada de comparación científica completa para candidatos IA; Gate 0 bloquea datos PIT; sin CLI | Ampliar validación con comparación DÍA-D real y `auto_ai_candidate_audit.py` | Gate 0 PIT y datos reales; D-01/D-05; E-04; muestra suficiente y costes declarados · etiquetas: gate0-pit, auditoria-cli, gate0-mencionado | 6 |
| E-06 | IA 5 · Gobierno y explicación: diferencias, evidencia, incertidumbre, autorización humana y explicación de rechazo | **3** | PARCIAL | No hay pantalla unificada de Inteligencia IA con hipótesis, comparación, robustez, costes, riesgos, incertidumbre y estado; explicación de por qué no aplicar no está completa | Ampliar UI (Fase G) y contrato de explicación/rechazo gobernado | E-01/E-04/E-05/E-07; contrato de explicación/rechazo; UI H-05 | 4 |
| E-07 | Controles duros IA: no cambiar límites, no activar dinero real, no crear órdenes, no reescribir evidencia, no usar futuro, no autovalidarse, no autopromocionarse | **3** | PARCIAL / controles implementados | Faltan pruebas sistemáticas de todos los intentos de abuso por API/worker y auditorías CLI `auto_ai_decision_audit.py`, `auto_ai_candidate_audit.py`, `auto_side_effects_audit.py` | Reutilizar controles; añadir batería adversarial y scripts de auditoría | E-01/E-04; batería adversarial por API/worker; `auto_side_effects_audit.py` y auditorías IA; política/evidencia inmutable · etiquetas: auditoria-cli | 4 |
| E-08 | Ciclo gobernado de mejora: diagnóstico → investigación → candidatos → PIT/walk-forward → validación independiente → shadow/PAPER → promoción autorizada | **3** | PARCIAL | No consta bucle completo ejecutado y certificado de extremo a extremo; rotación durable y canary/rollback pendientes | Ampliar por Fase F; no crear bucle paralelo al existente | E-01…E-07; D-04/D-05; Gate 0; rotación durable y canary/rollback F-04 · etiquetas: gate0-pit, gate0-mencionado | 6 |
### 4.6 Bloque F — Mejora continua, estrategias, promoción y rollback (5 requisitos)

| ID | Requisito | Grupo | Estado actual | Brecha concreta (carencia) | Próximo paso / acción | Dependencia y etiquetas | Ola |
| --- | --- | --- | --- | --- | --- | --- | --- |
| F-01 | Ciclo de vida de estrategia (`estudio` → `laboratorio` → `coach` → `finalista` → `validacion` → `promocion` → `active`) | **2** | IMPLEMENTADO SIN CERTIFICAR | Sin campaña certificada de competición/walk-forward; Gate 0 bloquea evidencia; sin rotación durable de mandato | Reutilizar FSM y gates; ampliar con auditorías CLI y persistencia durable | Evidencia LAB/DÍA-D/PAPER; Gate 0; aprobación humana; F-04 rotación durable; E-08 · etiquetas: gate0-pit, auditoria-cli, campana-real, gate0-mencionado | 4 |
| F-02 | Promoción solo con aprobación humana explícita; `activationAllowed` falso; ninguna IA se autopromociona | **2** | EXISTE como control | Falta flujo E2E de promoción con UI/flags y procedimiento operativo de autorización; no existe autorización de activación | Ampliar flujo gobernado y pruebas adversas; mantener autorización separada | E-07, F-01; UI/flags y procedimiento operativo de autorización; separación de aceptación técnica, operativa y autorización | 4 |
| F-03 | Shadow, PAPER y validación longitudinal antes de cambiar política activa | **3** | PARCIAL | Sin campaña longitudinal completa certificada; sin `auto_strategy_competition.py`/`auto_walk_forward_audit.py` | Completar campaña tras Gate 0 y auditorías CLI | D-04/D-05, Gate 0, muestra longitudinal, `auto_strategy_competition.py` y `auto_walk_forward_audit.py` · etiquetas: gate0-pit, auditoria-cli, gate0-mencionado | 6 |
| F-04 | Canary/despliegue controlado, monitorización, rollback y conservación de versión anterior | **4** | AUSENTE como certificación | Sin runbook, sin prueba de rollback/canary ni relación automática commit-versión-estrategia-política-artefacto | Crear procedimiento, pruebas y `AUTO_FAILURE_RECOVERY.md`; no implementar aún | Trazabilidad commit-versión-estrategia-política-artefacto; evidencia de versión anterior; entorno aislado; F-01/F-02 | 4 |
| F-05 | Verificación periódica, degradación y retirada de estrategia | **3** | PARCIAL | Faltan pruebas de degradación sostenida, retirada y benchmark de referencia en campaña real | Ampliar tests y auditoría de cadencia | Campaña real con benchmark de referencia y muestras independientes; Gate 0; F-01 · etiquetas: gate0-pit, campana-real, gate0-mencionado | 6 |
### 4.7 Bloque G — Supervisión, seguridad, auditoría y recuperación (8 requisitos)

| ID | Requisito | Grupo | Estado actual | Brecha concreta (carencia) | Próximo paso / acción | Dependencia y etiquetas | Ola |
| --- | --- | --- | --- | --- | --- | --- | --- |
| G-01 | Kill-switch dual: latch en memoria + persistencia durable; congelación fail-closed | **2** | IMPLEMENTADO SIN CERTIFICAR | Sin E2E de operador con worker real y DB que demuestre congelación y recuperación; sin runbook de incidentes | Reutilizar; añadir E2E aislado y runbook | Worker real y DB aislada; runbook de incidentes; pruebas E2E de operador | 3 |
| G-02 | Aislamiento de cuentas, auth y permisos; ninguna ejecución no autorizada | **2** | EXISTE / parcialmente certificado | Sin `auto_side_effects_audit.py`; falta evidencia de que ningún camino alternativo (worker/CLI/IA) escriba fuera del ámbito permitido | Reutilizar; crear auditoría de efectos secundarios y prueba de aislamiento de extremo a extremo | Contrato de auth/aislamiento y evidencia por cuenta; prueba E2E worker/CLI/IA; G-01 · etiquetas: auditoria-cli | 3 |
| G-03 | Reconciliación de cartera/órdenes/posiciones, estados explícitos y `UNKNOWN != 0` | **3** | PARCIAL | Sin contabilidad independiente ni reconciliación de diferencias inexplicadas con auditoría CLI; `auto_execution_reconciliation.py` ausente | Ampliar reconciliación y crear script | B-07 contabilidad independiente; datos/estados durables; UI Sistema y evidencia PAPER · etiquetas: auditoria-cli, contabilidad-independiente | 3 |
| G-04 | Evidencia inmutable, hashes y cadena artefacto-decisión-motor | **3** | PARCIAL | Sin firma/verificación externa; sin `auto_artifact_integrity.py` unificado para políticas, estrategias, propuestas y evidencias AUTO | Reutilizar scripts; crear auditoría de integridad y firma/verificación | Contrato de cadena artefacto-decisión-motor; clave/firma externa al productor; D-01/D-03 · etiquetas: auditoria-cli, verificacion-externa | 3 |
| G-05 | Invariantes de políticas y límites; límites no modificables por IA/estrategia | **3** | PARCIAL | Sin CLI `auto_policy_integrity_audit.py` ni inventario ejecutable de invariantes por política/version | Crear auditoría CLI y matriz de invariantes | Inventario ejecutable de invariantes por política/versión; E-07/F-02; política congelada/versionada · etiquetas: auditoria-cli | 3 |
| G-06 | Diagnóstico unificado de salud, incidentes, alertas y próximos procesos | **3** | PARCIAL | No existe Centro de Control AUTO unificado con los campos propuestos ni pantalla de Seguridad; alertas/incidentes no cerrados de extremo a extremo | Reutilizar resúmenes; rediseñar UI en Fase G | G-01/G-03/G-04 y datos de health/alertas; vista de Seguridad; H-02 · etiquetas: ui-e2e-accesibilidad | 5 |
| G-07 | Agregación de gates de aceptación y certificación de versión | **3** | PARCIAL | No existe `auto_release_acceptance.py` ni `AUTO_RELEASE_CERTIFICATION.md`; no hay sello de aceptación AUTO integral | Crear agregador, plantilla de evidencia y documento de certificación | D-07 y evidencias de todos los bloques; separación entre aceptación técnica, operativa y autorización de activación · etiquetas: gate0-pit, auditoria-cli | 6 |
| G-08 | Pruebas adversariales/side effects sin escrituras reales | **3** | PARCIAL | Muchas pruebas E2E son mock o requieren flags/entorno; faltan pruebas adversas obligatorias completas y auditoría de efectos secundarios | Ampliar campaña adversarial en Fase H; aislar pruebas destructivas en BD dedicada | Base de validación dedicada y flags/entorno aislado; G-02 y campaña de certificación · etiquetas: auditoria-cli | 3 |
### 4.8 Bloque H — UI, accesibilidad y documentación (11 requisitos)

| ID | Requisito | Grupo | Estado actual | Brecha concreta (carencia) | Próximo paso / acción | Dependencia y etiquetas | Ola |
| --- | --- | --- | --- | --- | --- | --- | --- |
| H-01 | Navegación AUTO comprensible: estado, cartera, operativa, riesgo, análisis, sistema y detalle de operación | **3** | EXISTE / parcial | La navegación propuesta de 9 dominios (Centro de control, Cartera, Operativa, Inteligencia IA, Laboratorio, Rendimiento, Seguridad, Datos, Evidencias) no está mapeada de forma completa; faltan IA/Laboratorio/Seguridad/Datos/Evidencias como pantallas propias | Reutilizar layout y rutas; diseñar mapa de dominios sin duplicar paneles existentes | Mapa de 9 dominios sin duplicar paneles; ADR-044/045; nuevas pantallas H-05/H-06/H-07 | 5 |
| H-02 | Pantalla principal / Centro de control: estado operativo, worker, último ciclo, conciliación, calidad de datos, versión política/estrategia, salud, cartera, actividad y mejora continua | **3** | PARCIAL | Faltan campos unificados de calidad de datos, versión de política/estrategia, salud de servicios, estado de mejora continua e IA; no hay pantalla única de Control | Ampliar Home/crear Centro de control que reuse datos existentes | G-06 y APIs/datos de worker, calidad, versión y mejora continua; estados reales sin mocks · etiquetas: ui-e2e-accesibilidad | 5 |
| H-03 | Pantalla Cartera: distribución, posiciones, sector, correlaciones, riesgo, efectivo/reservas, concentración, protección, evolución histórica | **3** | PARCIAL | La pantalla actual no presenta correlación, concentración, sector, riesgo agregado ni evolución histórica; el panel operativo está orientado a acciones y sigue etiquetado como CARTERA DEMO | Reutilizar OperationsPanel para ejecución; añadir vistas de exposición/riesgo/correlación y quitar dependencia de demo para estados reales | Datos de cartera v2, correlación y riesgo (B-01…B-05); estados/API reales; H-08 · etiquetas: ui-e2e-accesibilidad | 5 |
| H-04 | Pantalla Operativa: órdenes, entradas, salidas, fills, decisiones y por qué | **3** | PARCIAL | Falta claridad completa oportunidad → evaluada → candidata → autorizada → orden → ejecutada → posición → cerrada → resultado; filtros/ordenación de tablas no certificados | Reutilizar componentes; ampliar cadena visual y estados | Eventos/journal, órdenes, fills y motivos de veto (C-02, B-05/B-06); estados reales | 5 |
| H-05 | Pantalla Inteligencia IA: diagnósticos, hipótesis, experimentos, candidatos, propuestas, estado y explicación de rechazo | **4** | AUSENTE | Sin pantalla con campos hipótesis, evidencia, cambios, comparación, robustez, costes, riesgos, incertidumbre y estado | Crear pantalla/detección en Fase G reutilizando propuestas y evidencia | Contrato de explicación/rechazo E-06 y datos de propuestas; paneles existentes; H-08 · etiquetas: ui-e2e-accesibilidad | 5 |
| H-06 | Pantalla Rendimiento: P&L realizado/no realizado, costes, neto, drawdown, volatilidad, exposición, win rate, expectancy, regímenes, sectores, benchmark, muestra y `INCONCLUSIVE` | **3** | PARCIAL | No existe pantalla de Rendimiento con todos los bloques; no todos los estados muestran muestra/calidad de evidencia | Crear vista Rendimiento reutilizando métricas certificadas | Métricas certificadas D-01/D-04 y datos PIT/Gate 0 para reales; estados de muestra/calidad · etiquetas: ui-e2e-accesibilidad, gate0-mencionado | 5 |
| H-07 | Datos, Seguridad, Evidencias y Laboratorio como pantallas/unificación | **3** | PARCIAL | Faltan pantallas first-class de Datos (cobertura/PIT/procedencia), Seguridad (límites/incidentes/auditoría) y Evidencias (informes/versiones/trazabilidad); Laboratorio queda fuera de `/auto` | Diseñar mapa de información y reutilizar paneles; no duplicar plataformas | G-02/G-04/G-06, E-02/E-03 y datos PIT/procedencia; H-08 · etiquetas: ui-e2e-accesibilidad | 5 |
| H-08 | Accesibilidad WCAG 2.2 AA, responsive, lenguaje financiero, moneda visible, 0 ≠ ausencia, vetos explicados, gráficos con escalas/fechas/unidades, tablas filtrables/ordenables | **3** | PARCIAL | Playwright está skip-by-default salvo `E2E_RUN`/URL; muchas specs son mock; no hay certificación WCAG 2.2 AA de todos los estados reales ni auditoría de gráficos/tablas/filtros; faltan pantallas nuevas | Completar auditoría de accesibilidad, responsive y estados reales; no declarar PASS global por tests unitarios | Pantallas H-01…H-07 implementadas con estados reales; entorno E2E y fecha de referencia; matriz UI de estudios · etiquetas: ui-e2e-accesibilidad | 5 |
| H-09 | T17/T18: UI fiel al backend y E2E completo sin inyección de datos (PostgreSQL + API + worker + web) | **3** | PARCIAL / no certificado | Falta campaña completa AUTO/PAPER sin inyección con Gate 0 desbloqueado; E2E live requiere servidor/entorno; no hay aceptación operativa ni autorización | Reutilizar suites; ejecutar campaña E2E real en Fase D/H con base aislada | Gate 0 PASS, campaña PAPER/DÍA-D certificada, worker/API/DB aislados sin inyección; H-01…H-08 y D-02/D-04 · etiquetas: gate0-pit, ui-e2e-accesibilidad, campana-real, gate0-mencionado | 6 |
| H-10 | 16 documentos `AUTO_*.md` propuestos | **4** | AUSENTE como contrato | Documentos dispersos, auditorías históricas y ADRs no sustituyen contrato único AUTO | Mapear y crear/ampliar en Fase H; no duplicar ADRs ni `ARCHITECTURE.md` | Cierre/evidencia de bloques A–H, ADRs 044–057, matrices y dictámenes; decisión editorial de contrato único | 5 |
| H-11 | Trazabilidad por cambio: ADR, migración, regresión, evidencia reproducible, estado, changelog, rollback, relación commit-versión-estrategia-política-artefacto | **3** | PARCIAL / proceso no cerrado | No existe vínculo automático verificable para cada cambio AUTO ni procedimiento de rollback; faltan runbooks y certificación de versión AUTO | Ampliar proceso y evidencia en Fase H | H-10, F-04, G-04/G-07; proceso CI/evidencia por versión | 5 |

---

## 5. Dependencias, ruta crítica y olas de ejecución

### 5.1 Grafo simplificado de dependencias

```mermaid
flowchart TD
    G0["Gate 0 PIT historico (BLOCKED)"]
    SRC["Fuente sectorial historica admisible (Ruta A)"]
    W1["Ola 1: datos, identidad y auditorias"]
    W2["Ola 2: cartera y contabilidad"]
    W3["Ola 3: operativa y seguridad"]
    W4["Ola 4: IA gobernada y mejora"]
    W5["Ola 5: interfaz y documentacion"]
    W6["Ola 6: evaluacion real y certificacion"]
    SRC --> G0
    G0 --> W6
    W1 --> W2
    W2 --> W3
    W3 --> W5
    W4 --> W5
    W2 --> W6
    W3 --> W4
    W5 --> W6
```

### 5.2 Olas de inicio de trabajo

| Ola | Nombre | Requisitos | IDs | Condición respecto a Gate 0 |
| --- | --- | --- | --- | --- |
| **1** | Datos, identidad y auditorías con fixtures | 7 | `A-01`, `A-02`, `A-03`, `A-05`, `A-07`, `A-09`, `A-10` | Auditorías y contratos con fixtures adversariales; A-05 tiene cierre bloqueado por Gate 0 y A-03/A-10 condicionan validación real. |
| **2** | Cartera, asignador y contabilidad | 9 | `B-01`, `B-02`, `B-03`, `B-04`, `B-05`, `B-06`, `B-07`, `B-08`, `B-10` | Cartera v2, asignador y contabilidad con property-based, PG aislado y fixtures etiquetados; B-09 (veredicto de cartera) queda en ola 6. |
| **3** | Operativa autónoma, concurrencia, recuperación y seguridad | 12 | `C-01`, `C-02`, `C-03`, `C-04`, `C-05`, `C-06`, `G-01`, `G-02`, `G-03`, `G-04`, `G-05`, `G-08` | Operativa, concurrencia, recuperación y seguridad en BD aislada; G-03 condiciona validación real; G-07 queda en ola 6. |
| **4** | IA gobernada y mejora continua (controles) | 9 | `E-01`, `E-02`, `E-03`, `E-04`, `E-06`, `E-07`, `F-01`, `F-02`, `F-04` | Controles, FSM y evaluación con fixtures/sintéticos; E-03/E-04 condicionan validación real; F-01 tiene cierre bloqueado por Gate 0. |
| **5** | Interfaz y documentación | 11 | `G-06`, `H-01`, `H-02`, `H-03`, `H-04`, `H-05`, `H-06`, `H-07`, `H-08`, `H-10`, `H-11` | UI y documentación con estados reales/aislados; H-03/H-06/H-07/H-08 condicionan certificación real; H-09 queda en ola 6. |
| **6** | Evaluación real, Gate 0 y certificación final | 17 | `A-04`, `A-06`, `A-08`, `B-09`, `D-01`, `D-02`, `D-03`, `D-04`, `D-05`, `D-06`, `D-07`, `E-05`, `E-08`, `F-03`, `F-05`, `G-07`, `H-09` | Cierre bloqueado por Gate 0 o dependiente de campaña real PIT/PAPER; solo preparación aislada y honesta. |

### 5.3 Ruta crítica

1. **Insumo externo (fuera de los 65 requisitos):** conseguir un artefacto con constancia verificable de recepción real `<= 2026-11-02` para 81/81 instrumentos de LISTA ESTUDIO, con procedencia, versión, hash y mapping a IDs canónicos (Ruta A). Sin él, Gate 0 permanece `BLOCKED` de forma estructural y Ruta B sigue no autorizada.
2. **A-04 / A-06 / A-08:** completar la base PIT (sector, universo histórico y FX histórico) y las auditorías asociadas; A-04 no puede cerrarse con evidencia parcial.
3. **D-01 / D-02 / D-04 / D-05:** certificar corrida real DÍA-D, Modo A/B con worker real y PIT real sin inyecciones, campaña PAPER longitudinal (`≥4 días`, `≥2 regímenes`, `≥32 ciclos`, `UNKNOWN != 0`) y walk-forward/competición; requieren Gate 0 desbloqueado y aceptación funcional de PR #132.
4. **B-09 / D-06:** emitir veredicto de cartera separado del veredicto de estrategia, con contrato numérico y evidencia PAPER; no puede intercambiarse por un veredicto de estrategia.
5. **F-01 / F-03 / F-05 / E-05 / E-08:** completar competición, shadow/PAPER, degradación y veredictos separados con datos PIT reales.
6. **G-07 / H-09:** agregación final de gates y E2E real completo sin inyección; solo con todos los gates superados y decisión humana separada de activación.

### 5.4 Requisitos que pueden avanzar sin Gate 0

Los **47** requisitos con impacto `sin-dependencia` o `condiciona-validacion-real` pueden desarrollar mecanismos, pruebas unitarias, PG aislado, análisis adversarial y fixtures sintéticos **claramente etiquetados**, siempre que no se presenten como certificación PIT histórica ni como validación de resultados de estrategia. Para los requisitos con `condiciona-validacion-real`, el cierre debe esperar la validación real o documentar la limitación.

Para los 18 requisitos con `bloquea-cierre`, solo cabe preparación aislada, diseño y pruebas con fixtures sin declarar cierre ni veredicto real; el estado conservado es `NO CERRADO`.

---

## 6. Plan de trabajo por dependencias (sin implementar en esta auditoría)

| Orden | Ola | Objetivo | Entradas / precondiciones | Salida esperada | Gate 0 |
| --- | --- | --- | --- | --- | --- |
| 1 | Ola 1 | Consolidar contratos de calidad, identidad, OHLCV, calendario, frescura y auditorías CLI con pruebas adversarias | Matriz maestra, protocolo, fixtures sintéticos etiquetados; PG aislado para lo que aplique | Fichas de cierre con SHA + prueba reproducible + adversario + evidencia hasheada; sin declarar Gate 0 superado | A-05 depende de Gate 0; A-03/A-10 validación real condicionada; A-04/A-06/A-08 en ola 6 |
| 2 | Ola 2 | Certificar cartera v2: capital, asignador determinista, correlación, rebalanceo, ventas, contabilidad independiente y reconstrucción | Cartera v2 local, fixtures etiquetados, property-based, PG aislado; política congelada | `auto_allocator_audit.py`, `auto_correlation_audit.py`, `auto_sell_protection_audit.py`, `auto_execution_reconciliation.py` y libro contable independiente; B-09 (ola 6) queda bloqueado | B-01/B-02/B-03/B-04/B-07/B-10 con validación real condicionada; B-09 en ola 6 bloqueado |
| 3 | Ola 3 | Certificar operativa autónoma, leases/fencing, idempotencia, crash/chaos, kill-switch y aislamiento | PostgreSQL aislado, flags fail-closed, workers OFF salvo entorno de prueba aislado; fixtures/escenarios | Stress de concurrencia, chaos recuperable, FSM de orden, auditorías de lifecycle/seguridad y evidencias hasheadas; sin activar nada | G-03 con validación real condicionada; G-07 en ola 6 bloqueado |
| 4 | Ola 4 | Formalizar IA gobernada y mejora continua: roles, paquete reproducible, controles duros y FSM de promoción | Contratos existentes de `bolsa_ai`, propuestas y promoción; proveedor heurístico/`none`; pruebas adversarias | Contratos de 5 roles IA, `auto_ai_decision_audit.py`, `auto_ai_candidate_audit.py`, pruebas de no autopromoción; F-04 runbook canary/rollback | E-03/E-04 condicionados; F-01 bloqueado por Gate 0 |
| 5 | Ola 5 | Alinear interfaz y documentación: mapa de dominios, estados reales vs desconocidos, accesibilidad y 16 documentos `AUTO_*.md` | Contratos de datos/API, estados `UNKNOWN/INCONCLUSIVE`, paneles existentes, axe/Playwright en entorno disponible | Pantallas y documentos con trazabilidad a código/evidencia; sin presentar demo ni ausencia como 0 | H-03/H-06/H-07/H-08 condicionados; H-09 en ola 6 bloqueado |
| 6 | Ola 6 | Cerrar evaluación real y certificación final | Gate 0 PASS, fuente histórica Ruta A, aceptación funcional PR #132, campaña PAPER/DÍA-D real certificada | Dictamen por requisito con evidencia real, veredicto de cartera separado, agregador de gates y certificación final; activación humana separada | Todo el cierre depende de Gate 0 |

### 6.1 Siguientes pasos inmediatos (sin tocar código en esta auditoría)

1. **Mantener el estado:** Gate 0 `BLOCKED`, Ruta A aprobada, Ruta B no autorizada, `0/65` cerrados, PR #132 no aprobada, AUTO/PAPER no autorizado y workers `OFF`.
2. **Revisar y aceptar esta clasificación** como referencia de brecha; no cambia la matriz maestra ni los dictámenes 001/002.
3. **Si se autoriza trabajo posterior sin Gate 0:** empezar por la Ola 1 y la Ola 2 con fixtures etiquetados y fichas de cierre del protocolo §4; cada cierre propuesto debe pasar por verificador independiente.
4. **Si aparece un artefacto histórico admisible:** registrarlo fuera de los dictámenes históricos, verificar recepción real `<= 2026-11-02`, ejecutar plan sectorial y no reabrir 001/002.
5. **No crear los 21 scripts ni los 16 documentos en bloque** ni activar workers; cada entregable debe responder a un requisito con criterio verificable y evidencia.

---

## 7. Verificación, evidencia y limitaciones

- **Cobertura:** los 65 IDs `A-01`…`H-11` aparecen exactamente una vez; cuadran con `totalRequirements=65`, `closedCount=0` y los estados de la matriz maestra y de la adjudicación 002 (verificado por script en `verification.json`).
- **Integridad histórica:** `universe.json`, `pilot.json`, `preflight-estudio-pass1.json`, los 8 artefactos del manifiesto Gate 0, las 80 entradas de hashes de 001 y las 81 de 002 coinciden con sus referencias. No se modificó ninguna campaña histórica.
- **Alcance:** no se ejecutaron pruebas T01–T18, linters, migraciones, builds, conexiones de escritura ni workers. No se consultó el estado live de PR #132 ni de fuentes externas C1–C4.
- **Base de la clasificación:** la matriz maestra y la adjudicación 002 son la fuente de estados y carencias; esta auditoría no re-evalida el código ni sustituye una campaña de certificación. Las etiquetas de bloqueo son derivadas de esa documentación y se conservan trazables en el JSON.
- **Límite de los fixtures:** cualquier prueba con fixtures sintéticos debe etiquetarse y no puede presentarse como evidencia PIT histórica ni como validación de estrategia sobre el periodo `t0=2026-11-02`.
- **Evidencia generada:** `baseline.json`, `checks/REQUIREMENTS-BREACH-CLASSIFICATION.json`, `verification.json` y `hashes.sha256` en `validation_campaigns/auto-gap-2026-12-16/`.

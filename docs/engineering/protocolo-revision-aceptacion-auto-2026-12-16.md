# Protocolo de revisión y aceptación AUTO

- **Fecha:** 2026-12-16
- **Naturaleza:** documento de procedimiento, estrictamente documental. No implementa código, scripts, migraciones, configuración ni pruebas; no activa workers; no modifica bases de datos, ramas ni la PR #132.
- **Documento base:** [`auditoria-maestra-auto-2026-12-16.md`](./auditoria-maestra-auto-2026-12-16.md) (matriz única de aceptación y línea base de atribución).
- **Documento complementario:** [`matriz-aceptacion-dia-d-2026-12-15.md`](./matriz-aceptacion-dia-d-2026-12-15.md) (reglas PASS/FAIL/INCONCLUSIVE/NOT_RUN y gates DÍA-D).
- **Línea base de atribución:** `main` `04796120dc9148faea3963c9b0f295ce0d3a6d8b`; árbol local `28b5bea4b6185249f01a9ef03c2ea23d95ffb85a`; PR #132 `41532bd1d48a99bd4ac3d5a82ebadc8826f12094`.
- **Estado de partida que no se altera por este protocolo:** AUTO autónomo no aceptado; Gate 0 PIT histórico BLOCKED; PR #132 NO APROBADA; scripts AUTO propuestos 0/21; documentos AUTO propuestos 0/16; activación AUTO/PAPER no autorizada; cambios de código derivados ninguno.

---

## 1. Propósito y regla de independencia

Este protocolo regula cómo se comprueba cada cierre de la matriz maestra en la próxima revisión. Su objetivo es evitar que el avance documental, la existencia de un script o la cantidad de tests se confundan con autonomía demostrada.

Reglas de independencia:

1. Cada revisión parte de la matriz maestra y de sus IDs de requisito (`A-01`…`H-11`); no se crea una matriz paralela.
2. Un cambio de estado en la matriz solo es válido si cumple la triangulación completa de §2: **SHA exacto + prueba reproducible + evidencia persistida**.
3. La verificación de un cierre debe ser reproducible por un tercero a partir de los comandos y evidencias registrados; no se acepta «verificado localmente» sin ruta, hash y fecha.
4. La aceptación técnica, la aceptación operativa y la autorización de activación son decisiones separadas. Ninguna superación de pruebas autoriza merge de PR #132, activación de workers AUTO/PAPER, dinero real, cambio de política activa o modificación de límites.
5. Ante evidencia insuficiente, el veredicto debe ser `INCONCLUSIVE`, `NOT_RUN`, `BLOCKED` o el estado no cerrado que corresponda; nunca `PASS` ni `CERRADO`.
6. Un resultado negativo honesto es un resultado válido de la revisión; no se reescribe ni se oculta evidencia histórica para convertirlo en positivo.

---

## 2. Triangulación de cada cierre

Un cierre solo existe cuando las tres patas son válidas y apuntan al mismo sujeto auditado.

### 2.1 Pata 1 — SHA exacto y atribución

Cada conclusión y cada evidencia deben declarar:

- sujeto auditado (`main`, árbol local, rama de PR #132 u otro commit identificado);
- `code.sha` completo o abreviatura verificable con `git rev-parse`;
- rama y fecha del commit;
- estado del árbol: limpio o sucio (`git status --short`), lista de ficheros no rastreados y `dirtyDiffHash` si el árbol está sucio;
- versión de paquete/esquema cuando aplique;
- atribución de ficheros respecto a la base (`git diff --name-only <base>...<sujeto>`).

Regla de atribución:

- `main` `04796120` solo acredita la línea sellada de producto `v2.88.247-beta` y sus regresiones; no acredita aceptación AUTO integral.
- árbol local `28b5bea4` es la referencia de cartera v2, PIT de sectores, auditorías DÍA-D y ADR-057 locales; sus resultados no se atribuyen a la PR #132.
- PR #132 `41532bd1` solo se atribuye a los 18 ficheros de su diferencia frente a `main`; su aceptación funcional sigue NO APROBADA y no incluye cartera v2, PIT ni scripts de auditoría.
- Si el árbol está sucio, el SHA de commit no basta por sí solo: `dirtyDiffHash` y ficheros no rastreados deben quedar declarados en la evidencia.

Comandos de solo lectura para fijar la atribución (ver también §7):

```bash
git rev-parse HEAD
git rev-parse --abbrev-ref HEAD
git status --short
git diff --quiet
git diff --name-only
git diff --name-status
git diff --name-only main...HEAD
git diff --name-only main...41532bd1d48a99bd4ac3d5a82ebadc8826f12094
git rev-list --left-right --count main...HEAD
git log --oneline main..HEAD
```

### 2.2 Pata 2 — Prueba reproducible

Toda prueba debe registrarse con:

- comando exacto ejecutado desde la raíz del repositorio;
- target o fichero de test concreto y, si aplica, filtro `-k`;
- variables de entorno exigidas (por ejemplo `SECTOR_PIT_PG_REQUIRED=1`, `AUTO_V2_DURABLE_PG_REQUIRED=1`, `E2E_RUN=1`) y valores usados;
- base de datos/entorno: hermético, PostgreSQL real aislado, worker real aislado o Playwright;
- fixture, semilla o `campaignId` cuando proceda;
- resultado esperado y resultado observado, con código de salida;
- prueba positiva **y prueba adversaria**: debe demostrar que el mecanismo detecta el fallo previsto, rechaza o veta correctamente y falla de forma segura (fail-closed), no solo que pasa el camino feliz;
- idempotencia de la ejecución: repetir la prueba en las mismas condiciones debe producir el mismo veredicto y, si produce artefacto, el mismo hash.

Ningún test omitido, `skipped` o mock no declarado cuenta como `PASS`. Los tests destructivos deben ejecutarse en base dedicada aislada y declararse como tales.

### 2.3 Pata 3 — Evidencia persistida

La evidencia debe quedar persistida y ser verificable por un tercero:

- ruta exacta del artefacto/informe/log dentro del repositorio o del almacén de evidencias;
- hash (`sha256`) del artefacto y, si existe, del conjunto;
- fecha UTC y `campaignId`/`runId`;
- SHA auditado y `dirtyDiffHash` si procede;
- responsable técnico que la produjo y verificador independiente;
- estado del arte (PASS/FAIL/INCONCLUSIVE/NOT_RUN) y campos no medidos explícitos;
- vínculo con el ID de requisito de la matriz.

Evidencia existente que puede reutilizarse o referenciarse (previa comprobación de vigencia):

- `operability_runs/gate0-audit-2026-12-15/` (`preflight-estudio-pass*.json`, `pit-integrity-estudio-pass*.json`, `identity-estudio-pass*.json`, `manifest.json`);
- `operability_runs/sector-pit-dataset-watch/`, `operability_runs/sim-walk/`, `operability_runs/paper-window-certification/`, `operability_runs/daily-evidence/`, `operability_runs/dia-d-as-run/`, `operability_runs/operational-certification-20261106/`;
- `evidence_runs/`, `evidence_validations/` (artefactos de evidencia PAPER/DÍA-D y UI);
- `docs/engineering/evidence/v2.88.*`, `docs/engineering/evidence/auto-daily-chain-2026-10-23/`, `docs/engineering/evidence/auditoria-persistencia-2026-11-02/` y demás audit packs citados en la matriz;
- `artifacts/repro/`, `artifacts/pytest-v288-153.log` como precedente de salida reproducida.

Ruta de campaña prevista por el contrato del Campaign Runner: `validation_campaigns/<campaignId>/checks/`, `logs/`, `artifacts/`, `report.json`, `dictamen.md`. **Esta carpeta no existe todavía**; su creación y uso deben respetar el contrato y no se da por existente en esta revisión.

---

## 3. Estados y agregación

### 3.1 Estados de comprobación

Se reutilizan los cuatro estados de la matriz DÍA-D:

| Estado | Significado |
| --- | --- |
| `PASS` | Se ejecutó en las condiciones exigidas, produjo evidencia completa y cumplió el resultado esperado, incluidas las pruebas adversarias cuando apliquen. |
| `FAIL` | Se ejecutó y violó una condición exigida. |
| `INCONCLUSIVE` | Se ejecutó, pero la evidencia, cobertura o entorno son insuficientes (mocks con datos fabricados, worker ausente, procedencia incompleta, resultado parcial). |
| `NOT_RUN` | No se ejecutó o su prerrequisito no se ha cumplido. |

Regla de agregación de un gate o informe:

1. Si alguna comprobación obligatoria es `FAIL`, el gate es `FAIL`.
2. Si no hay `FAIL` pero alguna es `INCONCLUSIVE`, el gate es `INCONCLUSIVE`.
3. Si no hay `FAIL` ni `INCONCLUSIVE` pero alguna es `NOT_RUN`, el gate es `NOT_RUN`.
4. Solo es `PASS` si todas las comprobaciones obligatorias son `PASS`.
5. Si un prerrequisito duro no está cumplido (Gate 0 PIT), el gate o campaña afectado se mantiene `BLOCKED`/`NO SUPERADO` y no puede declararse `PASS` por agregación parcial.

### 3.2 Estado de cierre de un requisito de la matriz

Los estados de la matriz (`EXISTE`, `IMPLEMENTADO SIN CERTIFICAR`, `PARCIAL`, `BLOQUEADO`, `AUSENTE`) se conservan. Se añade `CERRADO` únicamente para un requisito de la matriz cuando se cumplen **todas** estas condiciones:

1. SHA de atribución inequívoco (árbol limpio o `dirtyDiffHash` declarado).
2. Existe prueba reproducible en las condiciones exigidas y se ejecutó con resultado `PASS`.
3. Existe prueba adversaria específica que demuestra que el mecanismo detecta el fallo previsto y falla de forma segura; no basta el camino feliz.
4. La evidencia está persistida, hasheada, fechada y enlazada al ID de requisito.
5. Se cumple el criterio de cierre de la columna correspondiente y las dependencias declaradas están cerradas o no bloquean el requisito.
6. El cierre no implica autorización de activación ni cambia la decisión sobre PR #132, dinero real o límites.

Si falta una sola condición, el requisito **no** es `CERRADO`; conserva su estado anterior y se documenta el motivo en la revisión. Un `CERRADO` no se convierte automáticamente en `PASS` de gate si quedan comprobaciones `INCONCLUSIVE` o `NOT_RUN`.

---

## 4. Plantilla de registro de cierre

Cada fila de la matriz que se pretenda cerrar debe tener una ficha de registro con este contenido mínimo. No se considera válida una fila sin todos los campos obligatorios.

| Campo | Contenido exigido |
| --- | --- |
| ID de requisito | `A-01`…`H-11` de la matriz maestra. |
| Requisito y criterio de cierre | Texto de la matriz y condición verificable aplicable. |
| SHA auditado | Commit completo, rama, fecha, `dirty` y `dirtyDiffHash` si procede; paquete/esquema si aplica. |
| Atribución | `main`, árbol local, PR #132 u otro sujeto; ficheros que acreditan el cambio. |
| Prueba reproducible (positiva) | Comando exacto, target, entorno, seed/fixture/`campaignId`, resultado y exit code. |
| Prueba adversaria | Escenario de fallo/mutación, comando, resultado esperado de detección y fallo seguro, resultado observado y exit code. |
| Evidencia persistida | Ruta(s), hash `sha256`, fecha UTC, responsable y verificador. |
| Estado de la comprobación | `PASS` / `FAIL` / `INCONCLUSIVE` / `NOT_RUN` (y `BLOCKED` si aplica a gate). |
| Dependencia | Requisito/gate/dato del que depende y estado de esa dependencia. |
| Responsable técnico | Rol/módulo responsable de la implementación y custodia de la evidencia. |
| Fecha de verificación y veredicto | Fecha UTC, veredicto de cierre (`CERRADO` o no) y observaciones/limitaciones. |
| Decisión de activación | Explícitamente separada; por defecto «no autorizada / no aplica». |

Sugerencia operativa (no crea carpetas por sí sola): persistir la ficha en `validation_campaigns/<campaignId>/checks/<bloque>-<id>.json` o en la evidencia equivalente que fije el Campaign Runner, sin sobrescribir evidencias previas.

---

## 5. Procedimiento paso a paso de la próxima revisión

1. **Fijar el sujeto.** Ejecutar los comandos de §7, anotar SHA, rama, estado limpio/sucio, diff y ficheros no rastreados. Declarar si la revisión se hace sobre el árbol local o sobre una PR.
2. **Leer la matriz maestra.** Localizar los IDs de requisito, su estado, criterio de cierre y dependencia. Confirmar el estado de Gate 0 y de la PR #132 antes de ejecutar cualquier comprobación.
3. **Preparar entorno aislado.** Usar base de validación dedicada, workers AUTO/PAPER desactivados, banderas fail-closed, datos virtuales o fixtures, sin dinero real ni escritura en base productiva. Las pruebas destructivas solo en base aislada.
4. **Ejecutar la campaña.** Reproducir los comandos por bloque (`T01`–`T18`, ver Anexo A), capturar exit codes, logs y artefactos. Ejecutar también las pruebas adversarias y de fallo seguro.
5. **Persistir y hashear evidencia.** Guardar artefactos/logs, calcular hashes, registrar fecha UTC, `campaignId`/`runId`, responsable y verificador. No modificar evidencia histórica.
6. **Adjudicar comprobaciones y gates.** Aplicar §3: primero `PASS/FAIL/INCONCLUSIVE/NOT_RUN` por comprobación, luego agregación de gates y `BLOCKED` por prerrequisito duro.
7. **Actualizar la matriz.** Solo mediante las reglas de §6 y con ficha de §4. Registrar fecha y SHA de la revisión; mantener el resto de estados.
8. **Emitir el informe de revisión.** Incluir SHA, matriz de resultados, cierres, carencias, evidencias, discrepancias y dictamen honesto. Distinguir aceptación técnica, aceptación operativa y autorización de activación.
9. **No activar nada.** Concluir explícitamente que no se autoriza merge de PR #132, activación de AUTO/PAPER, dinero real ni modificación de política o límites salvo decisión humana separada y documentada.

---

## 6. Reglas de actualización de la matriz

1. **Un cambio de estado exige una ficha de cierre válida.** Sin triangulación de §2 y ficha de §4, el estado no cambia.
2. **Solo se actualiza por revisión documentada.** Cada cambio debe incluir fecha, SHA, evidencia y responsable; no se admite cambio silencioso ni edición retroactiva de la conclusión.
3. **No se borra evidencia histórica ni se reescribe un PASS anterior.** Si una evidencia se invalida o un cierre se reabre, se conserva el registro anterior, se añade nota de reapertura con motivo y SHA, y se actualiza el estado.
4. **No se duplican filas ni IDs.** Un requisito nuevo recibe el siguiente ID libre de su bloque; los cambios de alcance se documentan en la fila o en nota enlazada, no creando una matriz paralela.
5. **Gate 0 sigue bloqueando.** Mientras Gate 0 PIT histórico siga `BLOCKED`/no superado, los requisitos dependientes (PIT, Gate 0, PAPER/DÍA-D real, veredicto de cartera) no pueden pasar a `CERRADO` por evidencia parcial.
6. **Hallazgos no equivalen a cierres.** Un script que existe, un documento creado o un test unitario adicional no convierten por sí solos una carencia en funcionalidad existente ni un requisito en `CERRADO`.
7. **Validación del cambio.** El responsable técnico propone y adjunta evidencia; el verificador independiente/certificación valida la triangulación. La aceptación operativa y la autorización de activación son decisiones humanas separadas y explícitas.
8. **Coherencia literal.** Los estados conservados en §0.4.3 de la auditoría maestra (`AUTO autónomo: No aceptado`, `Gate 0 PIT histórico: BLOCKED`, `PR #132: NO APROBADA`, `Scripts AUTO propuestos: 0/21`, `Documentos AUTO propuestos: 0/16`, `Activación AUTO/PAPER: No autorizada`, `Cambios de código derivados de esta auditoría: Ninguno`) no cambian sin el procedimiento anterior.

---

## 7. Reglas de atribución por SHA y comandos de referencia

### 7.1 SHAs fijados y contexto

| Sujeto | Rama / referencia | SHA | Uso permitido en la revisión |
| --- | --- | --- | --- |
| `main` | `mirror` / `v2.88.247-beta` | `04796120dc9148faea3963c9b0f295ce0d3a6d8b` | Acredita regresiones y criterios de la línea de producto; no acredita aceptación AUTO integral. |
| Árbol local | `feat/dia-d-por-valor-simulador` | `28b5bea4b6185249f01a9ef03c2ea23d95ffb85a` | Referencia de cartera v2, PIT de sectores, auditorías DÍA-D y ADR-057 locales. |
| PR #132 | `feat/dia-d-por-valor-simulador-funcional` | `41532bd1d48a99bd4ac3d5a82ebadc8826f12094` | Solo se atribuye a sus 18 ficheros frente a `main`; aceptación funcional NO APROBADA; no incluye cartera v2/PIT/scripts locales. |

### 7.2 Comandos de solo lectura

```bash
# Identidad del sujeto y estado del árbol
git rev-parse HEAD
git rev-parse --abbrev-ref HEAD
git status --short
git diff --name-only
git diff --name-status
git diff --quiet

# Existencia y tipo de los SHAs fijados
git cat-file -t 04796120dc9148faea3963c9b0f295ce0d3a6d8b
git cat-file -t 28b5bea4b6185249f01a9ef03c2ea23d95ffb85a
git cat-file -t 41532bd1d48a99bd4ac3d5a82ebadc8826f12094
git rev-parse --verify 28b5bea4b6185249f01a9ef03c2ea23d95ffb85a^{commit}

# Relación entre líneas base
git merge-base main HEAD
git merge-base main 41532bd1d48a99bd4ac3d5a82ebadc8826f12094
git merge-base --is-ancestor main HEAD
git rev-list --left-right --count main...HEAD
git rev-list --left-right --count main...41532bd1d48a99bd4ac3d5a82ebadc8826f12094
git log --oneline main..HEAD

# Ficheros atribuibles a cada sujeto
git diff --name-only main...HEAD
git diff --name-status main...HEAD
git diff --name-only main...41532bd1d48a99bd4ac3d5a82ebadc8826f12094
git diff --name-status main...41532bd1d48a99bd4ac3d5a82ebadc8826f12094

# Inspección de commits y presencia de ficheros en un árbol concreto
git show --stat --oneline <sha>
git show --name-status --format=fuller <sha>
git show --stat --oneline 28b5bea4b6185249f01a9ef03c2ea23d95ffb85a
git ls-tree -r --name-only <sha> -- apps/api-python/tests packages/py
git cat-file -e <sha>:<ruta>
git ls-files
```

Notas de uso:

- `git cat-file -e <sha>:<ruta>` devuelve 0 si el fichero existe en ese árbol; un `Test-Path` local no demuestra que el fichero esté en el commit auditado.
- `git diff --quiet` devuelve 0 con árbol rastreado limpio; los ficheros no rastreados deben listarse aparte con `git status --short`.
- Si el árbol está sucio, registrar el SHA del commit y además el hash del diff/no rastreados; no atribuir al commit cambios que solo existen localmente.
- En PowerShell, las variables de entorno de los comandos de prueba se fijan con `$env:VAR="1"; uv run ...`; en CI/Linux se usa `VAR=1 uv run ...`.
- Todos los comandos de esta sección son de solo lectura. Ninguno activa workers ni modifica base de datos.

---

## 8. Checklist de cierre por bloque A–H

**Nota de nomenclatura:** los IDs `A-01`…`H-11` corresponden al orden de los 8 bloques de la matriz maestra (Bloque 1 → A, Bloque 2 → B, …, Bloque 8 → H). No equivalen necesariamente a la letra de Fase: el Bloque 7 cubre Fases C/H y el Bloque 8 cubre Fases G/H.

- [ ] **Bloque A — Datos, identidad y PIT (`A-01`…`A-10`).** Gate 0 PIT histórico con export externo verificable y `t0=2026-11-02`; contrato común de calidad; OHLCV íntegro; PIT de sectores sin backdating; liquidez/ADV PIT sin fallback en `opening_permission.py`; universo/calendario/FX PIT versionados; scripts `auto_data_integrity_audit.py`, `auto_identity_audit.py`, `auto_lookahead_audit.py`, `auto_indicator_audit.py` con JSON reproducible y fallo seguro; pruebas `T01`–`T03`.
- [ ] **Bloque B — Cartera y contabilidad (`B-01`…`B-10`).** Property-based de capital/asignador/correlación/rebalanceo/ventas; libro contable independiente `Equity=Cash+MarketValue` sin diferencias inexplicables; `auto_allocator_audit.py`, `auto_correlation_audit.py`, `auto_sell_protection_audit.py`, `auto_execution_reconciliation.py`; reconstrucción tras reinicio; `PortfolioVerdict` separado; feedback durable sin autoactivación.
- [ ] **Bloque C — Operativa y autonomía (`C-01`…`C-06`).** FSM de orden completa (rechazo/cancelación/reintento); idempotencia durable; leases/fencing; `auto_worker_lifecycle_audit.py`, `auto_concurrency_stress.py`, `auto_chaos_recovery.py`; worker real con protección y alarma de máxima prioridad; kill-switch E2E aislado.
- [ ] **Bloque D — Evaluación PAPER/DÍA-D (`D-01`…`D-07`).** Gate 0 desbloqueado; artefacto de corrida real certificado y firma/verificación externa; Modo A/B con worker real y PIT real sin inyecciones; `auto_decision_replay.py`, `auto_strategy_competition.py`, `auto_walk_forward_audit.py`, `auto_paper_evidence_audit.py`; campaña PAPER ≥4 días/≥2 regímenes/≥32 ciclos con `UNKNOWN != 0`; veredictos separados; agregador de gates 0–5.
- [ ] **Bloque E — IA integrada (`E-01`…`E-08`).** Cinco roles formales; paquete reproducible modelo/prompt/entrada/salida/hash; fallback seguro; `auto_ai_decision_audit.py` y `auto_ai_candidate_audit.py`; aprobación humana explícita; controles duros y pruebas adversarias sin efectos; ciclo gobernado E2E.
- [ ] **Bloque F — Mejora continua (`F-01`…`F-05`).** FSM de estrategia y gates sin saltos; promoción solo humana con `activationAllowed=false`; shadow/PAPER longitudinal; rotación durable de mandatos; canary/rollback probado y runbook; degradación/retirada auditables.
- [ ] **Bloque G — Supervisión y seguridad (`G-01`…`G-08`).** Kill-switch dual con E2E de congelación/recuperación; aislamiento de cuentas y `auto_side_effects_audit.py`; reconciliación independiente con `UNKNOWN != 0`; `auto_artifact_integrity.py` con verificación externa; `auto_policy_integrity_audit.py`; Centro de Control unificado; `auto_release_acceptance.py` y `AUTO_RELEASE_CERTIFICATION.md`; campaña adversarial en BD aislada.
- [ ] **Bloque H — UI, accesibilidad y documentación (`H-01`…`H-11`).** Mapa de 9 dominios sin duplicar paneles; Centro de Control; Cartera con correlación/riesgo/evolución; Operativa con cadena completa y vetos; pantallas Inteligencia IA, Rendimiento, Laboratorio, Seguridad, Datos y Evidencias; WCAG 2.2 AA sobre estados reales; E2E real sin inyección con Gate 0 desbloqueado; 16 documentos `AUTO_*.md`; trazabilidad por cambio y rollback.

### 8.1 Límites y no-goals del protocolo

- **No autoriza** merge de PR #132 ni aceptación funcional de la misma.
- **No autoriza** activación de workers AUTO/PAPER, paso a dinero real ni ejecución de órdenes reales.
- **No autoriza** cambios de política activa, límites, umbrales o estrategias sin promoción gobernada y aprobación humana explícita.
- **No modifica** código, tests, migraciones, configuración, ADRs, `PROJECT_STATE.md`, ramas ni la PR #132.
- **No crea** los 21 scripts ni los 16 documentos propuestos; solo regula cómo se verificará su futura incorporación.
- **No convierte** documentación, PASS parcial, tests unitarios, mocks, E2E con mundo sembrado o scripts existentes en autonomía demostrada.

---

## Anexo A — Comandos reproducibles y evidencia por grupo T01–T18

Las rutas son relativas a la raíz del repositorio. El detalle de cada grupo y sus suites está en §4 de la auditoría maestra. No se ejecutaron estos comandos en esta revisión; se listan como referencia de reproducibilidad y deben archivarse sus salidas/hashes.

| Grupo | Comando reproducible (base; puede requerir filtro adicional) | Condición de entorno | Evidencia persistida esperada | Limitación |
| --- | --- | --- | --- | --- |
| T01 · Datos | `uv run --no-sync pytest packages/py/analytics/tests/test_data_freshness.py packages/py/application/tests/test_dia_d_sector_pit_import.py packages/py/application/tests/test_dia_d_sector_pit_dataset_analysis.py packages/py/application/tests/test_refresh_fundamentals_sector_capture.py packages/py/application/tests/test_dia_d_sim_pit_preflight.py packages/py/application/tests/test_dia_d_sim_audit.py packages/py/infrastructure/tests/test_instrument_sector_observation_repository.py apps/api-python/tests/test_dia_d_sector_pit_import_script.py apps/api-python/tests/test_dia_d_sector_pit_dataset_watch_script.py apps/api-python/tests/test_dia_d_sector_pit_gate0_analyze_script.py apps/api-python/tests/test_dia_d_sim_gate0_scripts.py -q`; `SECTOR_PIT_PG_REQUIRED=1 uv run --no-sync pytest apps/api-python/tests/test_sector_pit_pg.py -q`; scripts `dia_d_sim_pit_preflight.py`, `sim_walk_pit_integrity_audit.py`, `dia_d_sector_pit_import.py --dry-run` | Unitarios herméticos; PG real + Alembic head `078_sector_obs_provenance` para `test_sector_pit_pg.py`; scripts read-only, nunca migran automáticamente | `operability_runs/gate0-audit-2026-12-15/*.json` y `manifest.json`; `operability_runs/sim-walk/pit-preflight-OR-2026-11-02.json`; futuro `validation_campaigns/<campaignId>/checks/pit-*.json` | Fixtures en unitarios y PG real aislado; no acredita cobertura histórica ni supera Gate 0 |
| T02 · Identidad | `uv run --no-sync pytest packages/py/infrastructure/tests/test_instrument_identity_repository.py -q`; `AUTO_IDENTITY_CHAIN_PG_REQUIRED=1 uv run --no-sync pytest apps/api-python/tests/test_auto_identity_chain_battery_pg.py -q`; `uv run --no-sync pytest apps/api-python/tests/test_auto_identity_chain_pnl_residual_pg.py -q`; `sim_walk_identity_audit.py` | Repo unitario hermético; cadenas PG con PostgreSQL real + Alembic y flag fail-hard | `operability_runs/gate0-audit-2026-12-15/identity-estudio-pass*.json`; futuro `checks/identity-*.json` | PASS limitado a los 81 instrumentos ESTUDIO; no correspondencia transversal completa |
| T03 · Indicadores | `uv run --no-sync pytest packages/py/analytics/tests/test_indicators.py packages/py/analytics/tests/test_indicator_compute.py packages/py/analytics/tests/test_indicators_s9_validation.py packages/py/analytics/tests/test_no_lookahead.py packages/py/analytics/tests/test_feature_registry_golden.py packages/py/analytics/tests/test_macd_signal_warmup.py -q` | Hermético, sin PostgreSQL ni red; golden sintéticos versionados | Log reproducible en `validation_campaigns/<id>/checks/indicators-*.json` o `docs/engineering/evidence/<fecha>/README.md`; precedente `artifacts/repro/` | Unitarios/golden; sin CLI independiente ni mutación sistemática; no acredita datos reales |
| T04 · Selección | `uv run --no-sync pytest packages/py/application/tests/test_portfolio_auto_v2_fases_1_2.py packages/py/analytics/tests/test_signal_evaluate.py packages/py/application/tests/test_dia_d_sim_walk.py packages/py/application/tests/test_dia_d_sim_lab_pool.py packages/py/application/tests/test_dia_d_sim_lab_score.py packages/py/application/tests/test_dia_d_sim_mode_b_s51.py -q` | Hermético/sintético; `dia_d_certification.py` determinista | Futuro `checks/strategy-*.json` + artefacto/hash de selección; precedente `operability_runs/sim-walk/demo-s21.json` | Casos unitarios; sin property-based ni worker real; Mode B bloqueado por Gate 0 |
| T05 · Capital | `uv run --no-sync pytest packages/py/application/tests/test_portfolio_auto_v2_fases_1_2.py packages/py/application/tests/test_portfolio_reservation.py apps/api-python/tests/test_auto_m5_reservation_commit_fail_closed.py -q`; PG: `LIVE_PG_REQUIRED=1 uv run --no-sync pytest apps/api-python/tests/test_portfolio_auto_feedback_concurrency_pg.py -q` y `test_portfolio_reservation_pg.py` | Unitarios herméticos; PG real + Alembic para `*_pg.py`; base aislada; workers OFF; dinero virtual | Futuro `checks/accounting-*.json` y `reconciliation.json`; logs de pytest | Tests unitarios/PG; no campaña integral ni ledger independiente |
| T06 · Correlación | `uv run --no-sync pytest packages/py/application/tests/test_portfolio_auto_v2_fases_1_2.py -q` (no hay test dedicado de correlación) | Hermético/sintético | Futuro `auto_correlation_audit.py`/`checks/accounting-correlation.json` | Escenarios sintéticos limitados; sin correlación PIT real ni CLI |
| T07 · Compras | `uv run --no-sync pytest apps/api-python/tests/test_auto_simulation_worker.py apps/api-python/tests/test_auto_v2_worker_integration.py apps/api-python/tests/test_auto_engine_full_day_zero_human_intervention.py apps/api-python/tests/test_auto_env_flags_fail_closed.py apps/api-python/tests/test_auto_m6_m9_fail_closed.py -q` | Hermético con flags/mocks; integración real solo en entorno aislado con DB real y flags explícitas; nunca LIVE | Futuro `checks/execution-*.json` y artefactos del run; precedente `operability_runs/daily-evidence/<fecha>/evidence.json` | Mocks en su mayoría; no acredita worker real con PIT real |
| T08 · Ventas | `uv run --no-sync pytest apps/api-python/tests/test_auto_exit_permission_s6.py apps/api-python/tests/test_auto_v44_exit_governance.py apps/api-python/tests/test_auto_v44_exit_crash_matrix.py apps/api-python/tests/test_auto_v2_worker_integration.py packages/py/application/tests/test_portfolio_auto_v2_fases_1_2.py -q`; PG: `AUTO_RESERVATION_PG_REQUIRED=1 uv run --no-sync pytest apps/api-python/tests/test_auto_v44_exit_identity_pg.py -q` | Unitarios herméticos; PG real + Alembic y flag fail-hard | Futuro `checks/execution-sell-protection-*.json`; precedente `operability_runs/dia-d-as-run/` | Sell gate local; sin E2E real de protección ni alarma máxima |
| T09 · Ejecución | `uv run --no-sync pytest packages/py/application/tests/test_auto_daily_journal.py packages/py/application/tests/test_paper_evidence_reconciliation.py apps/api-python/tests/test_auto_v2_golden_day_evidence.py apps/api-python/tests/test_auto_v2_partial_fills.py packages/py/application/tests/test_applied_fills.py packages/py/application/tests/test_fill_pending_order.py -q`; PG: `AUTO_GOLDEN_DAY_V2_PG_REQUIRED=1 uv run --no-sync pytest apps/api-python/tests/test_golden_day_v2_process_pg.py -q` y `AUTO_FILL_CYCLE_SEAL_PG_REQUIRED=1 uv run --no-sync pytest apps/api-python/tests/test_auto_fill_cycle_seal_pg.py -q` | Unitarios herméticos; PG real + Alembic y flags fail-hard; base de validación | Futuro `checks/accounting-*.json` + `reconciliation.json`; precedente `evidence_runs/`, `operability_runs/daily-evidence/` | Hermético salvo PG real; conciliación de ciclo/día parcial; sin ledger independiente |
| T10 · Persistencia | `uv run --no-sync pytest apps/api-python/tests/test_auto_m8_durable_stores.py apps/api-python/tests/test_auto_v2_durable_cycle.py apps/api-python/tests/test_auto_v2_closed_bars_and_bar_idempotency.py -q`; PG: `AUTO_V2_DURABLE_PG_REQUIRED=1 uv run --no-sync pytest apps/api-python/tests/test_auto_v2_durable_pg.py -q` | Unitarios herméticos; PG real + Alembic y flag fail-hard; CI job `auto-v2-durable-pg` | Futuro `checks/lifecycle-*.json`; precedente `docs/engineering/evidence/auditoria-persistencia-2026-11-02/README.md` | PostgreSQL real en durable; falta combinación crash/reintento con contabilidad |
| T11 · Concurrencia | `uv run --no-sync pytest apps/api-python/tests/test_auto_v46_concurrent.py apps/api-python/tests/test_auto_p7_lease_claim.py -q`; `AUTO_P7_LEASE_PG_REQUIRED=1 uv run --no-sync pytest apps/api-python/tests/test_auto_p7_lease_claim_pg.py -q`; `LIVE_PG_REQUIRED=1 uv run --no-sync pytest apps/api-python/tests/test_portfolio_auto_feedback_concurrency_pg.py -q` | PG real + Alembic/DATABASE_URL y flags fail-hard; base aislada; workers OFF | Futuro `checks/lifecycle-concurrency-*.json`; logs de pytest/CI | Suites PG aisladas; sin stress formal ni todos los caminos de fencing |
| T12 · Recuperación | `uv run --no-sync pytest apps/api-python/tests/test_auto_v46_crash_recovery.py apps/api-python/tests/test_auto_v46_hardkill_recovery.py apps/api-python/tests/test_auto_v44_exit_crash_matrix.py packages/py/application/tests/test_dex2_crash_restart_cross_pid.py packages/py/application/tests/test_confirm_crash_restart.py -q`; `AUTO_HARDKILL_PG_REQUIRED=1 uv run --no-sync pytest apps/api-python/tests/test_auto_v46_hardkill_recovery_pg.py -q`; opcionales PG `test_auto_v46_crash_injection_pg.py`, `test_auto_v46_multiprocess_pg.py` | Herméticos/crash inyectado; `*_pg.py` con PG real + Alembic y flag fail-hard; reinicios cruzados en BD dedicada | Futuro `checks/lifecycle-recovery-*.json`; precedente `docs/engineering/evidence/auditoria-persistencia-2026-11-02/README.md` | Buena base crash/hardkill; sin chaos de servicios ni E2E de protección |
| T13 · PAPER | `uv run --no-sync pytest packages/py/application/tests/test_paper_window_certification.py -q`; `PAPER_WINDOW_CERT_PG_REQUIRED=1 PAPER_WINDOW_CERT_ACCOUNT=<cuenta> PAPER_WINDOW_CERT_VERSIONS=<v1,v2> uv run --no-sync pytest apps/api-python/tests/test_paper_window_certification_pg.py -q`; `v2_98_paper_window_certification.py` y `v2_100_operational_certification_evidence.py` | Certificador puro; PG real + Alembic y flag fail-hard; scripts read-only; no sustituye campaña real | `operability_runs/paper-window-certification/*`, `operability_runs/daily-evidence/*`, `operability_runs/operational-certification-20261106/`, `evidence_runs/`, `evidence_validations/` | Campaña real no certificada; `UNKNOWN != 0`; evidencia actual limitada a ciclos/R; Gate 0 bloquea |
| T14 · Estrategias | `uv run --no-sync pytest packages/py/application/tests/test_dia_d_sim_walk.py packages/py/application/tests/test_dia_d_sim_lab_pool.py packages/py/application/tests/test_dia_d_sim_lab_score.py packages/py/application/tests/test_dia_d_sim_mode_b_s51.py packages/py/application/tests/test_dia_d_as_run_eval.py packages/py/application/tests/test_strategy_shadow_phase.py packages/py/application/tests/test_paper_forward_phase.py packages/py/application/tests/test_strategy_verification_cadence.py apps/api-python/tests/test_dia_d_sim_run_worker.py apps/api-python/tests/test_dia_d_sim_value_run.py -q`; scripts `v2_101_baseline_arms.py`, `v2_102_dia_d_as_run.py`, `v2_219_dia_d_sim_walk_s21.py`, `v2_89_dia_d_auto_replay.py` en entorno aislado/read-only | Hermético/mock; Gate 0 BLOCKED impide Mode A/B reales; PR #132 NO APROBADA; no existe `test_dia_d_certification.py` ni `test_dia_d_as_run.py` con ese nombre | `operability_runs/sim-walk/demo-s21.json`, `operability_runs/dia-d-as-run/1484e253d2d54645945a6b1d7/*`, `docs/engineering/dictamen-externo-dia-d-as-run-2026-11-13.md` | Lógica/scripts base; sin campaña certificada; faltan scripts de competencia/reconciliación de sim walk |
| T15 · IA | `uv run --no-sync pytest packages/py/ai/tests/test_adaptation_schema.py packages/py/ai/tests/test_audit_sink.py packages/py/ai/tests/test_proxy_heuristic.py packages/py/ai/tests/test_golden_and_ollama.py apps/api-python/tests/test_ai_adaptation_routes.py -q`; `test_ai_authoring.py` solo con entorno de app/DB | Hermético con proveedor heurístico/`none`; `test_golden_and_ollama.py` puede requerir Ollama (marker `ollama`); `test_ai_authoring.py` excluido del job offline de CI | Sinks JSONL y futuros `checks/`/`logs/`; precedente `logs/estudio_auto_propose.jsonl` | Controles schema/audit sink/fallback y aprobación humana; proveedor live opcional; sin batería adversaria completa ni paquete reproducible |
| T16 · Seguridad | `uv run --no-sync pytest apps/api-python/tests/test_risk_control_auth.py apps/api-python/tests/test_account_evidence_policy.py apps/api-python/tests/test_auto_env_flags_fail_closed.py apps/api-python/tests/test_auto_m6_m9_fail_closed.py -q`; `test_auth.py`, `test_lifecycle_auth.py` (requieren app/DB); `CTA_PG_REQUIRED=1 ... test_accounts_closed_guard_pg.py`; `ACCOUNT_EVIDENCE_POLICY_PG_REQUIRED=1 ... test_account_evidence_policy_pg.py` | Auth/lifecycle_auth requieren PostgreSQL/DB y entorno de app; `*_pg.py` con PG real y flags fail-hard; resto hermético fail-closed | Futuro `checks/security-*.json`; precedentes `docs/engineering/evidence/certificacion-pg-c1-ds1-o2-2026-11-03/`, `contrato-dinero-ciclo-2026-11-15/`, `v2.88.*` | Auth/aislamiento/fail-closed bien probados; sin auditoría integral de efectos secundarios ni E2E kill-switch |
| T17 · UI | `pnpm --filter @bolsa/web test`; focalizado `pnpm --filter @bolsa/web exec vitest run src/features/auto src/features/auto-monitor src/features/auto-sim-walk`; Playwright mock/axe con `E2E_RUN=1` y specs `gp-e2e-v28865-auto-axe-mock.spec.ts`, `gp-e2e-ui5-0-axe-touched-routes-mock.spec.ts`, `gp-e2e-value-dia-d-sim-mock.spec.ts`, `gp-e2e-s5-auto-dia-d-bridge-mock.spec.ts`; integrado `E2E_RUN=1 E2E_INTEGRATION=1 E2E_ALLOW_DEV_DB=1 ... gp-e2e-ui5-0-axe-integrated.spec.ts` | Vitest jsdom; Playwright skip-by-default salvo `E2E_RUN=1` o `PLAYWRIGHT_BASE_URL`; axe integrado exige entorno real/dev DB y `E2E_INTEGRATION=1 E2E_ALLOW_DEV_DB=1` | `evidence_runs/mercado-chart-2026-11-02/*`; `logs/axe153.txt`; `docs/engineering/evidence/s2-mercado-2026-11-12`..`s5-rediseno-2026-11-12`, `backend-ui-asesor-2026-11-12`; futuro `validation_campaigns/<id>/ui/captures/` | 67 ficheros unitarios y 11 specs E2E AUTO/axe/paper; muchas mock; sin WCAG 2.2 AA sobre estados reales ni pantallas nuevas |
| T18 · E2E | `AUTO_DAILY_CHAIN_E2E_PG_REQUIRED=1 uv run --no-sync pytest apps/api-python/tests/test_auto_daily_chain_full_real_e2e_pg.py -q`; `AUTO_SCHEDULER_PROCESS_PG_REQUIRED=1 uv run --no-sync pytest apps/api-python/tests/test_a9_scheduler_process_pg_zero_human.py -q`; `uv run --no-sync pytest apps/api-python/tests/test_auto_engine_full_day_zero_human_intervention.py -q`; live Playwright `gp-e2e-auto-daily-chain-live.spec.ts` con `E2E_LIVE_REQUIRED=1 E2E_INTEGRATION=1 E2E_ALLOW_DEV_DB=1 E2E_RUN=1 AUTO_OPS_JOB_WORKER_ENABLED=true` y seed `scripts/dev/seed_estudio_daily_for_ui.py` | PG real + Alembic + `DATABASE_URL` y flags fail-hard; API FastAPI + worker durables + web para live; base aislada; workers AUTO/PAPER OFF; Gate 0 debe estar PASS para aceptación real | `docs/engineering/evidence/auto-daily-chain-2026-10-23/README.md`, `logs/e2e_daily_chain.log`, `operability_runs/estudio-chain/`, `docs/engineering/evidence/real-route-815ed4d0-2026-10-23/`; futuro `validation_campaigns/<campaignId>/{report.json,dictamen.md,checks/,logs/,artifacts/}` | E2E diario corrió sobre mundo sembrado determinista (`CLOCK_DAY=2026-10-05`), no PIT real de mercado; live requiere servidor; falta campaña integral con Gate 0 desbloqueado |

### A.1 Carpetas de evidencia verificadas

Existentes: `evidence_runs/`, `evidence_validations/`, `operability_runs/`, `docs/engineering/evidence/` (incluye `v2.88.*` y audit packs), `logs/`, `artifacts/`, `research/campaigns/`, `tests/fixtures/`.

No existentes en la fecha de la auditoría (no deben citarse como existentes sin crearlas y declararlo): `validation_campaigns/`, `audit_runs/`, `docs/engineering/dictamenes/`. `logs/tests/` existe pero solo contiene `.gitkeep` sin evidencia.

### A.2 Hallazgos de rutas para la próxima revisión

- No existen con nombre exacto `test_dia_d_certification.py` ni `test_dia_d_as_run.py`; la validación de `DiaDCertificationV1` está en `packages/py/application/tests/test_dia_d_as_run_eval.py`.
- Casos de uso que no deben confundirse: `dia_d_certification.py` y `dia_d_as_run.py` son módulos de producto.
- Scripts referenciados en matrices que no existen con nombre exacto: `sim_walk_accounting_reconciliation.py`, `sim_walk_artifact_integrity.py`, `sim_walk_run_lifecycle_audit.py`, `sim_walk_strategy_competition_audit.py`, `sim_walk_side_effects_audit.py`, además de los 21 scripts `auto_*.py` propuestos (0/21).
- Scripts PIT/Gate 0 existentes: `dia_d_sim_pit_preflight.py`, `dia_d_sector_pit_import.py`, `dia_d_sector_pit_dataset_watch.py`, `dia_d_sector_pit_gate0_analyze.py`, `sim_walk_pit_integrity_audit.py`, `sim_walk_identity_audit.py`, `sim_walk_causality_audit.py`, `_dia_d_sim_audit_common.py`.
- Scripts de evidencia existentes: `auto_evidence_run.py`, `auto_evidence_validate.py`, `paper_cycles_export.py`, `v2_98_paper_window_certification.py`, `v2_100_operational_certification_evidence.py`, `replay_artifact_digest.py`.

---

## Anexo B — Principios de verificación que no deben relajarse

1. Un script no está cerrado por existir: debe demostrar que detecta el fallo previsto y que falla de forma segura.
2. Un test no está cerrado por pasar: debe ejecutarse en las condiciones exigidas, incluir adversario y persistir evidencia hasheada.
3. Un cierre no atribuye cambios a una rama o PR que no los contiene; la separación `main` / árbol local / PR #132 se mantiene en cada informe.
4. Un PASS parcial o un sello de producto de `main` no equivale a aceptación operativa de AUTO ni a autorización de activación.
5. La decisión de activación es humana, explícita, separada y posterior a la aceptación técnica y operativa; hasta entonces AUTO permanece virtual/PAPER y este protocolo no autoriza dinero real.

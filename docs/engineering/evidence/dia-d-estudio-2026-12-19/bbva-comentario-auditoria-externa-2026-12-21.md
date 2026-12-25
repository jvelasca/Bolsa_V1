# Auditoría externa de PR #133 — paquete BBVA

> **Borrador no publicado.** Este fichero es un borrador de comentario para GitHub y no forma parte del paquete BBVA ni del commit auditado. No se ha publicado en GitHub ni se ha modificado la PR, la rama, el código o el CI.
>
> Referencia fija: HEAD `b075d1033a4d96a248469b6f42a8fb7f79fee6b3`, base `main` `04796120dc9148faea3963c9b0f295ce0d3a6d8b`.
>
> **Actualización 2026-12-21:** H1 y H2 se han corregido en el working tree local y se ha añadido un script de limpieza dry-run. Ver [§8](#8-actualización-de-remediación-2026-12-21). El paquete BBVA publicado y sus SHA-256 no se han tocado.

---

## Comentario de auditoría — PR #133

### 1. Alcance de la revisión

Revisión de solo lectura sobre GitHub y el repositorio, fijando como referencia el HEAD final `b075d1033a4d96a248469b6f42a8fb7f79fee6b3`.

| Comprobación | Resultado |
|---|---|
| Estado PR #133 | `OPEN`, no fusionada |
| Mergeable | `true` / `MERGEABLE` |
| HEAD | `b075d1033a4d96a248469b6f42a8fb7f79fee6b3` |
| Base `main` | `04796120dc9148faea3963c9b0f295ce0d3a6d8b` |
| Commits por delante de `main` | 63 |
| Commits por detrás de `main` | 0 |
| Ficheros modificados declarados por GitHub | 894 |
| Inserciones / eliminaciones | 947.046 / 1.149 |
| `main` frente al SHA base | Idénticos; la rama no ha adelantado ni modificado `main` |

#### Los cuatro commits nuevos

Comparación desde el HEAD anterior `8622a9cb`:

| Commit | Alcance |
|---|---|
| `1fca4f51` | Código, API, motor, UI, tests y verificador offline. |
| `c6df0bd9` | Evidencias BBVA, matriz, snapshot, manifiesto, acta y guía. |
| `94577d6a` | Corrección de normalización de rutas Windows/POSIX del verificador. |
| `b075d103` | Trazabilidad final documental en el acta. |

Estos cuatro commits modifican **59 rutas**. Esa tanda no incorpora PDFs, XBRL, caché PIT ni evidencias SAN o BME.

#### Cautela de alcance sobre la PR completa

El diff agregado de los 63 commits de la PR sí contiene elementos de commits anteriores: 7 ficheros `.pdf`, 207 ficheros `.log`, 361 ficheros bajo `validation_campaigns`, una captura SAN y el calendario BME. `data/pit-cache/` está en `.gitignore`.

Por tanto, esta revisión distingue dos alcances:

- El paquete BBVA recién incorporado y su trazabilidad (`1fca4f51` → `b075d103`).
- La revisión integral de PR #133, de 894 ficheros, que **no** se ha auditado línea por línea en su totalidad.

#### Límite explícito de esta auditoría

Se han descargado/leído los artefactos del paquete, analizado sus JSON y recalculado sus SHA-256. **No** se ha ejecutado el verificador de 565 comprobaciones en un entorno limpio independiente. El resultado `565/565` sigue siendo un resultado comunicado por el proyecto y la ejecución del verificador en CI, no una reproducción independiente completa desde este análisis. La prueba automatizada de CI exige `checks >= 100`, no exactamente 565 ([test_dia_d_bbva_evidence_audit.py L46](https://github.com/jvelasca/Bolsa_V1/blob/b075d1033a4d96a248469b6f42a8fb7f79fee6b3/apps/api-python/tests/test_dia_d_bbva_evidence_audit.py#L46)).

---

### 2. Integridad del paquete BBVA — PASS

Referencias del paquete en el SHA auditado:

- [Manifiesto SHA-256](https://github.com/jvelasca/Bolsa_V1/blob/b075d1033a4d96a248469b6f42a8fb7f79fee6b3/docs/engineering/evidence/dia-d-estudio-2026-12-19/bbva-evidence-manifest.json)
- [Guía de auditoría externa](https://github.com/jvelasca/Bolsa_V1/blob/b075d1033a4d96a248469b6f42a8fb7f79fee6b3/docs/engineering/evidence/dia-d-estudio-2026-12-19/bbva-guia-auditoria-externa-2026-12-21.md)
- [Acta de cierre BBVA](https://github.com/jvelasca/Bolsa_V1/blob/b075d1033a4d96a248469b6f42a8fb7f79fee6b3/docs/engineering/evidence/dia-d-estudio-2026-12-19/acta-cierre-estudio-dia-d-bbva-2026-12-21.md)
- [Validación BBVA](https://github.com/jvelasca/Bolsa_V1/blob/b075d1033a4d96a248469b6f42a8fb7f79fee6b3/docs/engineering/evidence/dia-d-estudio-2026-12-19/bbva-validacion-dia-d-2026-12-21.md)
- [Verificador offline](https://github.com/jvelasca/Bolsa_V1/blob/b075d1033a4d96a248469b6f42a8fb7f79fee6b3/apps/api-python/scripts/dia_d_bbva_evidence_audit.py)
- [Snapshot de política antes/después](https://github.com/jvelasca/Bolsa_V1/blob/b075d1033a4d96a248469b6f42a8fb7f79fee6b3/docs/engineering/evidence/dia-d-estudio-2026-12-19/bbva-policy-snapshot-antes-despues.json)

| Comprobación | Resultado |
|---|---|
| Ficheros declarados en el manifiesto | 10 |
| Tamaños coincidentes | 10/10 |
| SHA-256 coincidentes | 10/10 |
| SHA-256 del manifiesto | Coincide: `cf843ea2…5263c338` |
| SHA-256 del verificador offline | Coincide: `ea4a0295…6de9990f4` |
| Capturas PNG | 3 válidas, 859 × 918 |
| PDF CNMV usado por el preflight de BBVA | SHA-256 coincide con `2e945e435ac9a22c631e5718801f3927184b82e3d34cb31cf50a24001ecc58df` |

Los hashes del manifiesto usan una política explícita: LF para texto y bytes originales para PNG ([manifiesto L6](https://github.com/jvelasca/Bolsa_V1/blob/b075d1033a4d96a248469b6f42a8fb7f79fee6b3/docs/engineering/evidence/dia-d-estudio-2026-12-19/bbva-evidence-manifest.json#L6)). El verificador contempla rutas Windows y POSIX del snapshot en la corrección `94577d6a`. La guía describe la descarga desde un SHA fijo y la ejecución del verificador sin API, base de datos ni red.

El paquete declara `promotionAllowed=false` y `activationAllowed=false` ([manifiesto L21-L26](https://github.com/jvelasca/Bolsa_V1/blob/b075d1033a4d96a248469b6f42a8fb7f79fee6b3/docs/engineering/evidence/dia-d-estudio-2026-12-19/bbva-evidence-manifest.json#L21-L26)).

---

### 3. Matriz BBVA — PASS provisional / REFUTED económico

Los cuatro JSON de la matriz tienen:

- Estado `completed`.
- 1.279 sesiones y ventana `2021-12-21` → `2026-12-21`.
- `truncated=false`.
- `qualityGate.passed=true`.
- `declaredGaps=[]`.
- Todos los fills finales en estado `filled`.
- Sin posiciones abiertas ni órdenes pendientes al cierre.

| Modo | Perfil | Retorno neto | Fills (BUY/SELL) | Registros de cierre | Exposición media |
|---|---|---|---|---|---|
| A | `estudio_20` | +1,24 % (1,244108 %) | 20 (7/13) | 13 | 0,53 % |
| A | `estudio_concentrado` | +6,83 % (6,834771 %) | 20 (7/13) | 17 | 2,93 % |
| B | `estudio_20` | +4,25 % (4,253728 %) | 33 (14/19) | 19 | 1,08 % |
| B | `estudio_concentrado` | +22,54 % (22,535769 %) | 33 (14/19) | 19 | 5,32 % |

Buy & Hold común a los cuatro resultados: **+320,584769 %**. El Modo B registra **55 eventos de rotación** en ambos perfiles.

Lectura:

- Modo A concentrado **no alcanza** el objetivo interno del 20 %.
- Modo B concentrado **sí alcanza** el umbral interno del 15 %.
- Los cuatro resultados siguen siendo **REFUTED / `lags_buy_and_hold`**.

Precisiones estadísticas y de fuente:

- Los registros de cierre (13, 17 y 19) son **cierres de lotes**, no necesariamente operaciones independientes completas. La matriz tiene 7 entradas BUY en Modo A y 14 en Modo B. La validación documenta cierres por lotes.
- Los artefactos declaran `priceBasis=close` y explican que los ajustes por splits y dividendos no se reescriben en los fills. El +320,58 % no debe presentarse como un benchmark de rentabilidad total ajustada sin una comprobación adicional.
- Modo B declara `pitCatalogBasis=current_catalog_evaluated_historically`: selecciona históricamente dentro del catálogo actual; no demuestra que las definiciones disponibles fueran las mismas en cada fecha histórica.

Con esas cautelas, el dictamen económico REFUTED es claro, pero no equivale a una certificación histórica completa de la estrategia.

---

### 4. Hallazgo H1 — Persistencia global del feedback

**Severidad: requiere aceptación explícita o corrección antes del cierre.**

Los cuatro JSON de la matriz registran `feedbackApplied=true` y `feedbackJournalRecorded=true`, con acciones aplicadas:

- `reweight_down` (peso reducido; `weightDelta=-0.15`, `weightMultiplier=0.25`).
- `freeze_buys` (`buysFrozen=true`).
- `enqueue_relab` (`pendingRelab=true`).

El código de persistencia del feedback no solo escribe el diario. En [`persist_study_feedback_after_run`](https://github.com/jvelasca/Bolsa_V1/blob/b075d1033a4d96a248469b6f42a8fb7f79fee6b3/packages/py/application/src/bolsa_application/dia_d_study_feedback.py#L931-L1090) se construye la señal desde `result.strategyIdentity` ([L1060-L1075](https://github.com/jvelasca/Bolsa_V1/blob/b075d1033a4d96a248469b6f42a8fb7f79fee6b3/packages/py/application/src/bolsa_application/dia_d_study_feedback.py#L1060-L1075)) y se llama a `persist_feedback_actions` ([L1084-L1090](https://github.com/jvelasca/Bolsa_V1/blob/b075d1033a4d96a248469b6f42a8fb7f79fee6b3/packages/py/application/src/bolsa_application/dia_d_study_feedback.py#L1084-L1090)).

Cadena verificada:

1. `persist_feedback_actions` inserta eventos y hace upsert del snapshot de estado si recibe `state` ([portfolio_auto_feedback.py L1241-L1281](https://github.com/jvelasca/Bolsa_V1/blob/b075d1033a4d96a248469b6f42a8fb7f79fee6b3/packages/py/application/src/bolsa_application/portfolio_auto_feedback.py#L1241-L1281)).
2. El upsert escribe `PortfolioAutoFeedbackState` por cuenta ([L1140-L1170](https://github.com/jvelasca/Bolsa_V1/blob/b075d1033a4d96a248469b6f42a8fb7f79fee6b3/packages/py/application/src/bolsa_application/portfolio_auto_feedback.py#L1140-L1170); lectura en [L1081-L1094](https://github.com/jvelasca/Bolsa_V1/blob/b075d1033a4d96a248469b6f42a8fb7f79fee6b3/packages/py/application/src/bolsa_application/portfolio_auto_feedback.py#L1081-L1094)).
3. Las claves de estado priorizan `strategyDefinitionId` frente al instrumento ([`feedback_entity_keys` L299-L311](https://github.com/jvelasca/Bolsa_V1/blob/b075d1033a4d96a248469b6f42a8fb7f79fee6b3/packages/py/application/src/bolsa_application/portfolio_auto_feedback.py#L299-L311); [`_write_keys` L314-L323](https://github.com/jvelasca/Bolsa_V1/blob/b075d1033a4d96a248469b6f42a8fb7f79fee6b3/packages/py/application/src/bolsa_application/portfolio_auto_feedback.py#L314-L323)).
4. `entry_is_buy_frozen` y `weight_for` consumen esas claves ([L875-L894](https://github.com/jvelasca/Bolsa_V1/blob/b075d1033a4d96a248469b6f42a8fb7f79fee6b3/packages/py/application/src/bolsa_application/portfolio_auto_feedback.py#L875-L894) y [L164-L171](https://github.com/jvelasca/Bolsa_V1/blob/b075d1033a4d96a248469b6f42a8fb7f79fee6b3/packages/py/application/src/bolsa_application/portfolio_auto_feedback.py#L164-L171)).
5. El worker AUTO carga ese estado ([auto_simulation_worker.py L1910-L1921](https://github.com/jvelasca/Bolsa_V1/blob/b075d1033a4d96a248469b6f42a8fb7f79fee6b3/apps/api-python/src/bolsa_api/background/auto_simulation_worker.py#L1910-L1921)) y la evaluación de nuevas entradas usa `entry_is_buy_frozen` ([auto_v2_entry.py L2141-L2149](https://github.com/jvelasca/Bolsa_V1/blob/b075d1033a4d96a248469b6f42a8fb7f79fee6b3/packages/py/application/src/bolsa_application/auto_v2_entry.py#L2141-L2149)).

Los identificadores de estrategia de la matriz son:

- Modo A: `preset:price_above_sma200`.
- Modo B: `preset:bollinger_lower_bounce` (según `valueVerdict.strategyDefinitionId` y `strategyIdentity.strategyDefinitionId`).

Nota de trazabilidad: en los cuatro diarios, `before.strategyDefinitionId` muestra `preset:price_above_sma200`. Ese campo `before` se construye desde el TOP finalista ([dia_d_study_feedback.py L1026-L1035](https://github.com/jvelasca/Bolsa_V1/blob/b075d1033a4d96a248469b6f42a8fb7f79fee6b3/packages/py/application/src/bolsa_application/dia_d_study_feedback.py#L1026-L1035)), mientras que la clave escrita en el estado sale de `result.strategyIdentity` ([L1060-L1069](https://github.com/jvelasca/Bolsa_V1/blob/b075d1033a4d96a248469b6f42a8fb7f79fee6b3/packages/py/application/src/bolsa_application/dia_d_study_feedback.py#L1060-L1069)); para Modo B esa identidad es `preset:bollinger_lower_bounce`. El estado queda por cuenta (`default-account-seed` en el diario), no aislado por instrumento.

El snapshot de política antes/después demuestra ausencia de cambios en la política activa, políticas guardadas, finalista y digests: política activa `enabled=false`, versión 1; política guardada `Estudio SAN DÍA-D` con `enabled=true` sin cambios; finalista versión 18 sin cambios; `activationAllowed=false`. Pero **no incluye** el estado `PortfolioAutoFeedbackState` (weights, buyFrozen, pendingRelab) antes y después. Solo incluye un `valueFeedbackLatest` de lectura. Por tanto, no demuestra que no hubiera otros cambios persistentes.

No hay evidencia de que esto haya generado órdenes o posiciones reales: la política activa está deshabilitada y el consejo de apertura se registra como `proposed`, sin crear órdenes ni modificar posiciones. Pero sí existe una mutación persistente que puede afectar al comportamiento futuro cuando AUTO vuelva a habilitarse, incluyendo otros instrumentos de la cuenta que usen los mismos presets.

**Dictamen H1:** requiere aceptación explícita del alcance global del feedback o aislamiento por instrumento. Si se pretendía que la matriz solo afectase a BBVA, el alcance actual no cumple ese aislamiento.

---

### 5. Hallazgo H2 — El preflight de UI no es completamente fail-closed

**Severidad: P2, bloqueo de lanzamiento.**

El endpoint `GET /api/v1/dia-d-sim/pit-preflight` está publicado ([dia_d_sim.py L334](https://github.com/jvelasca/Bolsa_V1/blob/b075d1033a4d96a248469b6f42a8fb7f79fee6b3/apps/api-python/src/bolsa_api/api/v1/routes/dia_d_sim.py#L334)) y el servicio devuelve bloqueantes y fecha mínima certificable. El comportamiento normal, cuando el preflight ya ha respondido, funciona.

Hueco detectado:

- `launchBlocked` solo considera bloqueado si `ok === false` o hay error; no bloquea mientras el preflight está cargando ni cuando el resultado es `null` ([value-dia-d-simulator.tsx L491-L508](https://github.com/jvelasca/Bolsa_V1/blob/b075d1033a4d96a248469b6f42a8fb7f79fee6b3/apps/web/src/features/auto-sim-walk/value-dia-d-simulator.tsx#L491-L508)).
- El botón no exige `preflightQ.isSuccess` ni que exista un resultado positivo ([L1417-L1429](https://github.com/jvelasca/Bolsa_V1/blob/b075d1033a4d96a248469b6f42a8fb7f79fee6b3/apps/web/src/features/auto-sim-walk/value-dia-d-simulator.tsx#L1417-L1429)).
- La mutación de creación comprueba `preflightBlocked` y `preflightError`, pero no exige explícitamente `preflight.ok === true` ([L739-L762](https://github.com/jvelasca/Bolsa_V1/blob/b075d1033a4d96a248469b6f42a8fb7f79fee6b3/apps/web/src/features/auto-sim-walk/value-dia-d-simulator.tsx#L739-L762)).
- La UI puede mostrar «consultando cobertura…» o «no consultado» sin bloquear el lanzamiento ([L1341-L1361](https://github.com/jvelasca/Bolsa_V1/blob/b075d1033a4d96a248469b6f42a8fb7f79fee6b3/apps/web/src/features/auto-sim-walk/value-dia-d-simulator.tsx#L1341-L1361)).

Además, el `POST /api/v1/dia-d-sim/runs` no invoca el endpoint GET de preflight ([dia_d_sim.py L266-L315](https://github.com/jvelasca/Bolsa_V1/blob/b075d1033a4d96a248469b6f42a8fb7f79fee6b3/apps/api-python/src/bolsa_api/api/v1/routes/dia_d_sim.py#L266-L315)). El worker sí aplica controles propios: congela contexto sectorial y liquidez PIT y falla explícitamente si faltan (`pit_context_missing`, `pit_sector_missing`, `pit_liquidity_missing`, [dia_d_sim_run_worker.py L98-L116 y L160-L178](https://github.com/jvelasca/Bolsa_V1/blob/b075d1033a4d96a248469b6f42a8fb7f79fee6b3/apps/api-python/src/bolsa_api/background/dia_d_sim_run_worker.py#L98-L178)); la carencia de FA PIT impide certificar y aplicar feedback. Por ello, esto no equivale a poder generar órdenes reales, pero sí permite encolar una ejecución sin haber obtenido una respuesta positiva del preflight.

Los tests de UI cubren el caso `ok=false` ([value-dia-d-simulator.test.tsx L1280-L1305](https://github.com/jvelasca/Bolsa_V1/blob/b075d1033a4d96a248469b6f42a8fb7f79fee6b3/apps/web/src/features/auto-sim-walk/value-dia-d-simulator.test.tsx#L1280-L1305)), pero no el estado `loading` ni `data === null` (no hay `isLoading: true` ni `preflight: null` en la suite).

**Dictamen H2:** defecto P2 de bloqueo de lanzamiento. Para que el contrato sea realmente fail-closed, la UI debe exigir respuesta positiva (`preflightQ.isSuccess && preflight?.ok === true`) y el servidor debería aplicar una comprobación equivalente o documentar expresamente que el preflight es solo informativo.

---

### 6. CI y gobernanza

#### 5/5 workflows en el HEAD final

Verificado en GitHub Actions para `b075d1033a4d96a248469b6f42a8fb7f79fee6b3`:

| Workflow | Resultado |
|---|---|
| Python CI | Success |
| Frontend CI | Success |
| Optimize lab | Success |
| Fase 2 scientific | Success |
| Gitleaks | Success |

Detalles relevantes:

- Python CI ejecutó la suite Python (tests passed, skipped y warnings), Ruff, import-linter y mypy; también el test PostgreSQL específico `dia-d-feedback-pg`.
- Frontend CI ejecutó la suite Vitest (427 ficheros de test, 3.232 tests passed).
- Optimize lab y Fase 2 scientific pasaron sus suites Python y frontend; sus smoke API opcionales se saltaron porque el backend no estaba disponible.
- Gitleaks no detectó secretos en el rango escaneado (30 commits, aproximadamente 4,18 MB).

También se comprueba la corrección del fallo inicial: en `c6df0bd9`, Python CI falló en `test_real_bbva_evidence_passes`; `94577d6a` añadió la normalización de rutas Windows/POSIX y su prueba, y la ejecución posterior pasó.

Precisión: la API de estados combinados del commit no devuelve contextos de estado independientes (`statuses=[]`); lo verificado son los cinco workflows de GitHub Actions en `success` y sus check runs en `completed/success`.

#### Handoff y revisión formal

El comentario de handoff [issuecomment-7922354963](https://github.com/jvelasca/Bolsa_V1/pull/133#issuecomment-7922354963) está verificado: incluye el SHA final, los cinco enlaces de CI, no contiene caracteres de control ni corrupción y declara que la certificación externa queda pendiente.

Estado de gobernanza observado en la PR:

- Reviews formales: 0.
- Hilos de revisión: 0.
- Revisores solicitados: ninguno.
- Merge state: `CLEAN`.
- El cuerpo de la PR declara `protected=false` para la protección de rama. Esa configuración administrativa no se ha consultado directamente con las herramientas disponibles; conviene resolverla antes de cualquier fusión para que las revisiones y comprobaciones exigidas no dependan solo de disciplina manual.

---

### 7. Dictamen final

| Área | Dictamen |
|---|---|
| Publicación y trazabilidad | PASS |
| Integridad SHA-256 del paquete | PASS |
| JSON y matriz BBVA | PASS provisional |
| CI remoto | PASS 5/5 |
| Resultado económico | REFUTED en los cuatro casos |
| Aislamiento del feedback (H1) | Requiere aceptación o corrección |
| Bloqueo del preflight (H2) | P2 pendiente |
| Auditoría externa formal | Pendiente |

El paquete BBVA está bien publicado y sus artefactos son íntegros, pero no se da todavía PASS global a PR #133.

Antes de considerar su cierre:

1. Resolver o aceptar expresamente el alcance del feedback persistente (H1).
2. Corregir el estado desconocido/cargando del preflight (H2).
3. Pedir una revisión formal y establecer protección de rama.

Salvaguardas que deben mantenerse: PR #133 abierta, `main` intacta, sin fusión ni promoción de estrategias; `activationAllowed=false`, política activa deshabilitada (`enabled=false`) y AUTO/PAPER/SIM real apagados. La rentabilidad de Modo B concentrado supera el umbral interno, pero no el benchmark y no justifica promoción.

---

### 8. Actualización de remediación (2026-12-21)

Esta sección documenta la corrección local posterior al borrador anterior; el análisis histórico de §1–§7 se conserva como fotografía del SHA auditado. No se han regenerado ni modificado el manifiesto BBVA, sus 10 ficheros declarados, la guía, el acta ni la validación publicados.

#### H1 — Feedback del estudio aislado por instrumento

- `persist_study_feedback_after_run` construye ahora `FeedbackSignalEvent` con `strategy_definition_id=None`. El motor `portfolio_auto_feedback` sigue usando la misma precedencia para los demás productores (self-eval, vigilancia, etc.); solo el feedback persistido por el estudio DÍA-D escribe claves por `instrument_id`.
- Un veredicto REFUTED de BBVA congela y reponder a `BBVA` (`instrument_id`) sin congelar `preset:price_above_sma200`/`preset:bollinger_lower_bounce` ni afectar a otro instrumento de la misma cuenta que comparta preset.
- Tests añadidos/actualizados en `packages/py/application/tests/test_dia_d_study_feedback.py`: el test de freeze/relab espera la clave de instrumento y se añade un caso de aislamiento frente a otro instrumento y frente al preset.

#### H2 — Preflight fail-closed en UI y servidor

- **UI (`value-dia-d-simulator.tsx`):** `preflightReady = preflightQ.isSuccess && preflight !== null && preflight.ok === true` y `launchBlocked = !preflightReady`. El botón queda deshabilitado en carga, `null`, error, `ok=false` o respuesta incompleta; la mutación `createM` vuelve a exigir la condición positiva con mensajes diferenciados, y el panel distingue «consultando…», error, no consultado y bloqueo.
- **Tests UI (`value-dia-d-simulator.test.tsx`):** se cubren loading, `null`, error de red, `ok=false` y `ok=true`, además de la comprobación de que no se llama a `createDiaDSimRun` cuando el preflight no está listo. Los lanzamientos existentes esperan a que el preflight resuelva.
- **Servidor (`POST /api/v1/dia-d-sim/runs`, `dia_d_sim.py`):** para runs con `valueSymbol`, antes de encolar se invoca `collect_pit_preflight_report` con `identifiers=[valueInstrumentId or valueSymbol]`, `t0`, `allow_sector_as_of_fallback`, `universe_mode="value"` y origen `argument:valueInstrumentId`/`argument:valueSymbol`. Si `ok is not True` se responde `409` con `detail.code="pit_preflight_blocked"`, `message` legible, `t0`, `gaps`/`blockingGaps` y `messages`/`gapMessages`, sin crear ni encolar run. Los runs genéricos sin `valueSymbol` mantienen el comportamiento previo.
- **Tests servidor:** `test_dia_d_sim_value_run.py` verifica argumentos del preflight y rechazo `409` sin encolar; los tests de creación por valor existentes mockean el preflight `ok=True`.

#### Limpieza del estado antiguo (solo dry-run en esta tarea)

- Nuevo CLI `apps/api-python/scripts/dia_d_bbva_feedback_cleanup.py`:
  - Dry-run por defecto con `create_readonly_database` (solo lectura); `--apply` explícito.
  - Filtra por `--account-id` (obligatorio), `--instrument-id` (por defecto BBVA `cmvqgdwcw0001xn4gctx3pvn0`) y `--run-id` repetible.
  - Selecciona eventos `PortfolioAutoFeedbackEventRow` con `payload["detail"]` que empieza por `dia_d_study:` y `instrument_id` coincidente.
  - Emite JSON con eventos encontrados, conteo por acción, estado actual (`PortfolioAutoFeedbackState`), estado planificado y plan de borrado/refold.
  - Con `--apply`, borra solo los IDs seleccionados y reconstruye el snapshot con `rehydrate_feedback_state` + `upsert_feedback_state_snapshot` a partir de los eventos restantes, sin tocar otros instrumentos ni eventos ajenos al estudio.
- Tests en `apps/api-python/tests/test_dia_d_bbva_feedback_cleanup.py`: filtrado, parser dry-run, dry-run sin escritura, `--apply` selectivo con refold, no-op sin coincidencias y uso de BD de solo lectura en dry-run.
- **No se ha ejecutado `--apply` contra la base de datos real en esta tarea.** El paquete BBVA publicado conserva sus artefactos y hashes originales; cuando se decida limpiar la BD, conviene revisar primero el informe dry-run de la cuenta afectada.

#### Verificación local ejecutada

- Backend focalizado: `137 passed` sobre `test_dia_d_study_feedback.py`, `test_portfolio_auto_feedback.py`, `test_dia_d_sim_route_freeze.py`, `test_dia_d_sim_value_run.py`, `test_dia_d_sim_pit_preflight_route.py` y `test_dia_d_bbva_feedback_cleanup.py`.
- Frontend focalizado: `44 passed` en `value-dia-d-simulator.test.tsx`.
- Nota de alcance: son verificaciones locales focalizadas, no una ejecución completa de CI ni una reproducibilidad independiente del paquete. La remediación queda documentada también en la enmienda de ADR-056.

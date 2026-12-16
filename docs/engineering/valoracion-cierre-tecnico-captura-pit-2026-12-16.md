# Valoración del cierre técnico de la captura sectorial PIT — verificación independiente y límites

- **Fecha:** 2026-12-16
- **Naturaleza:** verificación de solo lectura + ejecución local de pruebas. No modifica código, migraciones, versiones ni CHANGELOG; no commitea ni publica.
- **Árbol verificado:** rama local `feat/dia-d-por-valor-simulador` en `2c12e364` con cambios PIT **sin commitear** en el árbol de trabajo (repositorio de observaciones, migraciones `077`/`078`, importador/análisis PIT y `test_sector_pit_pg.py` sin trackear).
- **Referencia publicada:** PR [#132](https://github.com/jvelasca/Bolsa_V1/pull/132), head `41532bd1`, base `main` `04796120`, `OPEN`/`MERGEABLE`, checks verdes y **sin revisión aprobada**. Su lista de ficheros **no contiene** el subsistema de captura sectorial PIT: lo verificado aquí es el árbol local, no el contenido publicado de la PR.
- **Alcance de los resultados:** los resultados reproducidos (99 tests PIT PASS, 6 tests PostgreSQL reales sin skips PASS, Ruff PASS, mypy PASS) corresponden al **árbol local**, **NO** al contenido publicado de la PR #132, y **no** se atribuyen al SHA `41532bd1`. La captura PIT no está incluida en los ficheros de la PR #132 y la aceptación funcional de la PR #132 es **NO APROBADA**.
- **Registro documental:** esta documentación se registra localmente **sin commit**, y la captura PIT sigue **fuera** de los ficheros publicados en la PR #132.

## 1. Dictamen de la valoración comunicada

La valoración externa comunicada califica como **PASS técnico de implementación y verificación comunicada** el cierre de concurrencia y atomicidad de la captura sectorial PIT, respaldado por seis pruebas contra PostgreSQL real sin skips.

La verificación independiente **reproduce** las suites y las seis pruebas PostgreSQL, pero **matiza tres de las once afirmaciones** y detecta un hueco operativo relevante en la observabilidad de conflictos (ver §3 y §4). En consecuencia:

- Se acepta como **estabilizado según pruebas locales reproducidas** el núcleo de captura: restricción única en base de datos, inserción `ON CONFLICT DO NOTHING` con relectura, savepoint por unidad de trabajo y rollback exterior conjunto de catálogo y observación.
- **No se acepta sin matices** que «contadores solo contabiliza escrituras confirmadas», que «todo conflicto concurrente es fail-closed» ni que «sesión compartida serializa por instrumento».
- **No cambia el dictamen operativo:** histórico `t0=2026-11-02` **BLOCKED**, Gate 0 **NO SUPERADO**, PR #132 **NO APROBADA**, AUTO/PAPER **SIN ACTIVACIÓN**.

La separación de criterios se mantiene: **captura robusta**, **datos históricos válidos** y **aceptación funcional** son tres criterios diferentes.

## 2. Ejecución local reproducida (2026-12-16)

Entorno: Windows, `.venv` Python 3.12.13, contenedor local `bolsa-postgres` healthy. Los resultados de esta sección se reprodujeron sobre el **árbol local**, no sobre el contenido publicado de la PR #132 ni atribuidos al SHA `41532bd1`.

| Comprobación | Resultado |
| --- | --- |
| Suites PIT (9 ficheros, ver desglose) | **99 passed** |
| PostgreSQL real `apps/api-python/tests/test_sector_pit_pg.py` con `SECTOR_PIT_PG_REQUIRED=1` | **6 passed, 0 skipped** |
| `ruff check` sobre los 10 ficheros PIT (implementación + pruebas PG) | **All checks passed!** |
| `mypy` sobre los 10 ficheros PIT | **Success: no issues found in 10 source files** |

Desglose de las suites PIT (99 tests):

- `packages/py/application/tests/test_dia_d_sector_pit_import.py`: 4
- `packages/py/application/tests/test_dia_d_sector_pit_dataset_analysis.py`: 30
- `packages/py/application/tests/test_refresh_fundamentals_sector_capture.py`: 9
- `packages/py/application/tests/test_dia_d_sim_pit_preflight.py`: 6
- `packages/py/infrastructure/tests/test_instrument_sector_observation_repository.py`: 8
- `apps/api-python/tests/test_dia_d_sector_pit_import_script.py`: 5
- `apps/api-python/tests/test_dia_d_sector_pit_dataset_watch_script.py`: 14
- `apps/api-python/tests/test_dia_d_sector_pit_gate0_analyze_script.py`: 10
- `apps/api-python/tests/test_dia_d_sim_gate0_scripts.py`: 13

Las seis funciones de `test_sector_pit_pg.py` (todas `async def`, sin parametrizar):

1. `test_concurrent_record_observation_same_payload_single_row_idempotent`
2. `test_concurrent_record_observation_different_payload_single_row_conflict`
3. `test_concurrent_insert_observations_same_batch_inserts_once_and_conflict_does_not_overwrite`
4. `test_capture_failure_rolls_back_savepoint_logs_error_and_counts_failed`
5. `test_outer_rollback_reverts_catalog_and_observation_together`
6. `test_batch_partial_failure_and_retry_do_not_duplicate_or_count_reverted`

Nota de honestidad: el fichero PG hace `pytest.skip` si no hay PostgreSQL/Alembic salvo `SECTOR_PIT_PG_REQUIRED=1`; el «0 skips» reproducido se garantizó forzando esa variable en un entorno con PostgreSQL real accesible.

## 3. Verificación por afirmación

| # | Afirmación comunicada | Veredicto | Evidencia principal |
| --- | --- | --- | --- |
| 1 | Inserción concurrente `ON CONFLICT DO NOTHING` | PASS | `instrument_sector_observation_repository.py:234-258` y `:309-321` (`pg_insert(...).on_conflict_do_nothing(index_elements=[instrument_id, as_of]).returning(id)`). Tests PG 1 y 3. |
| 2 | Clasificación de duplicados por relectura de fila confirmada | PASS con matiz | Relectura tras `RETURNING` vacío (`:257-272`); devuelve `duplicate` o `conflict`. La comparación de «idéntica» ignora `retrieved_at` (`:225-232`), por lo que se conserva el `retrieved_at` original. Depende de READ COMMITTED (default del engine). |
| 3 | Conflictos concurrentes: rollback y código 2, fail-closed | PARTIAL | Cumple en el **importador CLI** (`apps/api-python/scripts/dia_d_sector_pit_import.py:168-170`, `:189-237`; test de script `:263-294`). **No** en el refresh de captura: `refresh_instrument_fundamentals.py:138-150` solo registra `logger.warning` y cuenta `conflict`; el savepoint confirma los updates de catálogo y `execute` devuelve éxito. El test PG 2 (conflicto concurrente en repo) no ejerce rollback ni código 2. |
| 4 | Fila desaparecida: error explícito | PASS (código/unit) | `RuntimeError("sector_observation_conflict_without_row")` en `instrument_sector_observation_repository.py:267-270`; test unitario con fake. Ningún test PG lo cubre. |
| 5 | Atomicidad del refresh: savepoint por instrumento | PASS | `refresh_instrument_fundamentals.py:191-207` (`async with begin_nested()`) alrededor de `_persist_capture_unit` (`:150-170`). Test PG 4: fallo inyectado revierte catálogo + observación, deja sesión usable y `failed=1`. |
| 6 | Sesión compartida: serialización por instrumento | PASS con matiz | `refresh_instrument_fundamentals.py:298-304` crea **un único** `asyncio.Lock` por batch cuando hay sesión compartida y `:343-347` lo toma por instrumento; no son locks independientes por instrumento: serializa todo el lote (incluido el I/O Yahoo dentro del lock). Es seguro para la sesión, pero no aporta paralelismo. Test PG 6 con `concurrency=2`. |
| 7 | Batch parcial: continúa con otros instrumentos | PASS | `refresh_instrument_fundamentals.py:313-329`: catch por instrumento, `failed += 1`, el batch continúa. Test PG 6 confirma que el bueno persiste, el malo no y el reintento no duplica. |
| 8 | Contadores: solo contabiliza escrituras confirmadas | **PARTIAL / engañoso** | Los contadores se incrementan cuando el repositorio devuelve el outcome, **antes del commit** (`refresh_instrument_fundamentals.py:127`, `:137`; agregado en `:328`/`:332`). `inserted` representa **inserciones ejecutadas**, no necesariamente **filas finalmente confirmadas**: el test con rollback exterior lo demuestra (`inserted=1` con 0 filas tras rollback). El contador en memoria nunca se revierte; además, en el fallo del instrumento el batch suma primero el contador (`:326-329`), por lo que un `failed` no revierte un `inserted` ya incrementado de la misma ejecución. Un intento revertido por rollback exterior no se descuenta. Esto no invalida la prueba de atomicidad, pero impide presentar el contador como número de observaciones persistidas. |
| 9 | Rollback exterior revierte catálogo y observación juntos | PASS | Test PG 5: otro observador ve 0 filas antes del commit; `session.rollback()`; `sector` y `profile_snapshot` quedan `None`. |
| 10 | Clave `(instrument_id, as_of)` protegida por restricción de base de datos, no por comprobación previa | PASS con matiz | Migración `077_instrument_sector_obs.py:52-57` (`UniqueConstraint`), FK cascade `:35-41`; modelo `tables.py:3677-3689`. `record_observation` no hace SELECT previo: INSERT ... ON CONFLICT RETURNING y solo relee si no insertó. Matiz: el `upgrade()` de 077 hace early-return si la tabla ya existe (`:29-31`), lo que en un entorno con tabla preexistente podría omitir la constraint. |
| 11 | Unidad de trabajo: sector + perfil + observación PIT bajo un savepoint; si falla, revierte todo | PASS con matiz | `refresh_instrument_fundamentals.py:150-170` y `:191-207`; test PG 4. Matiz: sin `clean_sector` no hay savepoint y solo se actualiza `profile_snapshot` (`:193-195`); si el objeto de sesión no expone `begin_nested` hay fallback **sin** savepoint (`:198-213`). El fallo del test PG 4 se inyecta con un fake (`_FailingSectorObservations`), no con un error SQL real; el rollback del savepoint sí es PostgreSQL real. |

## 4. Hallazgos y límites detectados en la revisión adversarial

1. **El watcher nunca puede observar conflictos desde la base de datos.** `dia_d_sector_pit_dataset_watch.py:151-173` es de solo lectura: abre conexión read-only, carga las observaciones de la tabla y llama a `analyze_sector_pit_dataset`. El analizador solo genera `conflicts` cuando la secuencia de entrada contiene dos filas con la misma clave `(instrument_id, as_of)` (`dia_d_sector_pit_dataset_analysis.py:234-260`), pero la restricción única de `077` impide que la tabla tenga esas dos filas. Los conflictos del refresh tampoco se persisten: solo quedan en `logger.warning` y en un contador en memoria que los llamadores principales (`scans.py`, `run_fundamental_screener.py`) ignoran. Consecuencia: **los conflictos de captura son invisibles para el watcher y solo visibles en logs/contadores**. El watcher **no puede reconstruir conflictos no persistidos**: la restricción única impide dos filas para la misma identidad y fecha. Un conflicto **no equivale a observación histórica aceptada**. Cuando el analizador recibe conflictos por entrada (función pura o lote de importación), sí los expone en `issues`/`conflicts`/`conflictSummary`, marca `BLOCKED` y el watcher devuelve código `2`.
2. **Contadores no confirmados por commit (afirmación 8).** Ver §3. La evidencia PostgreSQL reproduce contador `inserted=1` con cero filas tras rollback exterior. `inserted` contabiliza inserciones ejecutadas, no filas finalmente confirmadas; el contador refleja outcomes del repositorio y del savepoint interno, no la transacción exterior. No invalida la prueba de atomicidad, pero no debe presentarse como número de observaciones persistidas.
3. **Conflicto en refresh no fail-closed (afirmación 3).** Existe diferencia semántica entre el **importador** (aborta ante conflictos concurrentes, fail-closed, código `2`) y el **refresh automático** (registra advertencia y puede terminar correctamente). En el refresh, un conflicto en la captura de un instrumento no detiene el refresh ni revierte la actualización de catálogo: se confirma la unidad y se incrementa `conflict`. El fail-closed con código 2 existe en el importador CLI, no en la captura. Un conflicto no equivale a observación histórica aceptada.
4. **Serialización global, no por instrumento (afirmación 6).** El lock es único por batch sobre la sesión compartida; **no es un lock individual por instrumento**. Evita el uso concurrente incorrecto de `AsyncSession`, pero **serializa también el I/O de red con Yahoo**. Debe documentarse como característica de rendimiento/concurrencia, **no como paralelismo por instrumento**. Es correcto para la seguridad de la sesión y está cubierto por PG, pero la afirmación «serialización por instrumento» describe el alcance, no la granularidad real.
5. **Watcher y errores de base de datos.** `main` del watcher no captura excepciones de `_snapshot` (`dia_d_sector_pit_dataset_watch.py:227-256`); un fallo de conexión/query termina con traceback y código 1, no con el `2` documentado para bloqueo/timeout.
6. **Informe del importador.** `plan.summary()` emite contadores `toInsert/duplicates/conflicts/rejected`, pero las claves posteriores del dict los sobrescriben con listas (`dia_d_sector_pit_import.py:146-163`); los conflictos quedan visibles como lista detallada, aunque un consumidor que espere `report["conflicts"]` numérico puede confundirse.
7. **Migración `078`.** Añade columnas `NOT NULL` sin default (`078_sector_obs_provenance.py:31-43`); sobre una tabla no vacía el upgrade fallará (fail-closed, sin comprobación explícita de filas).
8. **Fechas.** El comportamiento separa `as_of` (día de observación/captura) y `retrieved_at` (instante UTC de recepción); el docstring del analizador advierte que `as_of` no es fecha de efectividad (`dia_d_sector_pit_dataset_analysis.py:14-17`). El docstring del importador CLI lo describe como fecha «conocida/efectiva según la fuente» (`dia_d_sector_pit_import.py:10`): ambigüedad documental a corregir si se toca el importador; la validación lo trata como fecha de observación (`<= retrieved_at` y `<= today`).

## 5. Verificaciones pendientes y límites de Gate 0 (siguen abiertos)

1. **Refresh reales sobre el universo completo:** medir cobertura, duplicados, conflictos y fallos; no heredar cifras de suites ni de lotes sintéticos.
2. **Evolución temporal de las observaciones:** comprobar la serie histórica sin asumir que una captura diaria equivale a una fuente independiente.
3. **Interpretación del watcher:** verificar que interpreta los nuevos registros y que los conflictos no quedan ocultos por los contadores agregados (hoy los conflictos de captura solo quedan en logs y el watcher no puede reconstruirlos; ver §4.1).
4. **Gate 0 — temporalidad PIT:** la fecha de adquisición es parte de la validez PIT. Si `t0=2026-11-02`, una observación descargada en diciembre con `retrieved_at` de diciembre **no demuestra disponibilidad el 2 de noviembre**; no debe retrofecharse ni usarse como evidencia histórica válida. La auditoría PIT exige `date(retrieved_at) >= as_of` y `date(retrieved_at) <= t0` para las filas con `as_of <= t0` (`dia_d_sim_pit_audit.py:296-327`), por lo que ese export **no** supera G0-PIT-03.
5. **Gate 0 — orquestador:** `dia_d_sector_pit_gate0_analyze.py:276-288` invoca la causalidad sin `--pack`, dejándola en `NOT_RUN` (manifest `NOT_PASSED`). El orquestador **no puede producir `PASS` con la invocación actual**; si la causalidad queda `NOT_RUN` porque no recibe `--pack` y `--decision-day`, el resultado global no puede ser `PASS`. Ejecutar la causalidad por separado **no equivale** a que el orquestador haya certificado el conjunto de gates. Obtener datos sectoriales no basta: hay que resolver la ejecución completa de la auditoría causal antes de declarar Gate 0 superado.

El plan asociado para obtener cobertura histórica verificable para Gate 0 (`t0=2026-11-02`) se registra en [`plan-cobertura-historica-sector-pit-gate0-2026-12-16.md`](./plan-cobertura-historica-sector-pit-gate0-2026-12-16.md).

## 6. Estado consolidado del proyecto tras esta valoración

| Frente | Estado |
| --- | --- |
| Captura PIT | implementación técnica PASS comunicado (matices adversariales §3 y §4) |
| Cobertura histórica verificable | BLOCKED |
| Gate 0 | NO SUPERADO |
| DÍA-D PR #132 | NO APROBADA |
| AUTO / PAPER | SIN ACTIVACIÓN |
| Documentación | Registrada localmente (sin commit) |

La documentación queda registrada localmente **sin commit**. La captura PIT sigue **fuera** de los ficheros publicados en la PR #132 y la aceptación funcional de la PR #132 es **NO APROBADA**.

## 7. Conclusión y separación de asuntos

Se mantienen separados dos asuntos:

1. **Cierre técnico de la captura PIT:** estabilizado según las pruebas locales reproducidas, con los matices adversariales registrados (§3 y §4). Los contadores de captura (`inserted`, etc.) **no deben interpretarse como persistencia confirmada**. No se añade más complejidad al subsistema de captura.
2. **Cobertura histórica para `t0=2026-11-02`:** **bloqueada** hasta disponer de una fuente con requisitos temporales y de procedencia verificables (`date(retrieved_at) <= t0`, sin retrofechar, con `source`/`source_reference`/`source_version` válidos y cobertura completa). La descarga actual de Yahoo **no es solución** para el histórico de noviembre.

No hay justificación para abrir otra fase, modificar el plan ni autorizar merge o activación.

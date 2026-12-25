# Plan de cobertura histórica sectorial PIT para Gate 0 (`t0 = 2026-11-02`)

- **Fecha:** 2026-12-16
- **Naturaleza:** plan de investigación y operación en solo lectura. **No implementa código, no añade complejidad al subsistema de captura PIT, no importa datos ni ejecuta migraciones.** Las acciones con efecto (importación controlada) quedan explícitamente condicionadas y requieren aprobación aparte.
- **Estado consolidado (sin cambio):** Captura PIT: implementación técnica PASS comunicado · Cobertura histórica verificable **BLOCKED** · Gate 0 **NO SUPERADO** · DÍA-D PR [#132](https://github.com/jvelasca/Bolsa_V1/pull/132) **NO APROBADA** · AUTO/PAPER **SIN ACTIVACIÓN** · Documentación registrada localmente (sin commit).
- **Contexto:** el cierre técnico de la captura PIT (ver [`valoracion-cierre-tecnico-captura-pit-2026-12-16.md`](./valoracion-cierre-tecnico-captura-pit-2026-12-16.md)) estabiliza la captura desde diciembre de 2026, pero **no reconstruye** el histórico de noviembre. Captura robusta, datos históricos válidos y aceptación funcional son tres criterios distintos. Los resultados de pruebas reproducidos son del árbol local, **no** del contenido publicado en la PR #132 ni atribuibles al SHA `41532bd1`; la captura PIT sigue fuera de los ficheros publicados en la PR #132 y su aceptación funcional es **NO APROBADA**.
- **Registro documental:** esta documentación se registra localmente **sin commit**.

## 1. Hallazgos críticos verificados antes de planificar

1. **El watcher analiza la base de datos, no un fichero.** `dia_d_sector_pit_dataset_watch.py` no acepta `--input`: abre sesión READ ONLY, lee `instrument_sector_observations` y ejecuta `analyze_sector_pit_dataset` (líneas 139-186; verificado también en la revisión anterior).
2. **`status=COMPLETE` del watcher no equivale a Gate 0 PASS.** El análisis del watcher/importador no comprueba `retrieved_at <= t0`; en cambio, `sim_walk_pit_integrity_audit.py` / `dia_d_sim_pit_audit.py:296-352` exige, para cada fila histórica con `as_of <= t0`, `date(retrieved_at) >= as_of` y `date(retrieved_at) <= t0` (issue `sector_retrieved_after_t0`), y lo mismo para la observación seleccionada (`:347-350`, `sector_retrieved_after_t0_selected`).
3. **Consecuencia directa para `t0=2026-11-02` (temporalidad PIT):** la fecha de adquisición es parte de la validez PIT. Un export descargado en diciembre de 2026 con `retrieved_at` real de diciembre **no demuestra disponibilidad el 2 de noviembre** ni supera G0-PIT-03, aunque describa clasificaciones de noviembre; no debe usarse como evidencia histórica válida. Hace falta una fuente/artefacto con constancia verificable de recepción **entre `as_of` y `2026-11-02`**. **No retrofechar `retrieved_at`.**
4. **`--dry-run` del importador es realmente de solo lectura** (sesión READ ONLY, sin migraciones); **sin `--dry-run` ejecuta `ensure_migrated()` y escribe en BD** (`apps/api-python/scripts/dia_d_sector_pit_import.py:91-107`). No usarlo para inspección.
5. **El importador tiene una lista de fuentes prohibidas más laxa que la auditoría/análisis:** el importador solo rechaza exactamente `instruments.sector`, `instruments_current`, `catalog_current`, `catalog` (`dia_d_sector_pit_import.py:39-45`); la auditoría/análisis usan `is_forbidden_sector_source` con alias y prefijo `instruments.sector*` (`dia_d_sim_pit_audit.py:32-59`). Un nombre como `instruments_sector` pasaría el dry-run y bloquearía después el watcher/auditoría. Usar un nombre externo inequívoco.
6. **El orquestador `dia_d_sector_pit_gate0_analyze.py` no puede emitir `PASS` con el código actual:** invoca `sim_walk_causality_audit.py` con `--t0/--estudio` y sin `--pack` (`:276-288`); en esa modalidad `G0-PIT-09`/causalidad queda `NOT_RUN` y el manifest sale `NOT_PASSED` con código 2 (`:338-357`). Si la causalidad queda `NOT_RUN` porque no recibe `--pack` y `--decision-day`, el resultado global **no puede ser `PASS`**. Ejecutar la causalidad por separado **no equivale** a que el orquestador haya certificado el conjunto de gates. Obtener datos sectoriales no basta: hay que resolver la ejecución completa de la auditoría causal antes de declarar Gate 0 superado. La causalidad requiere `--pack <pack.json> --decision-day <D>` por el procedimiento de Gate 0, fuera del manifest agregado, o un cambio futuro no incluido en este plan. **No se toca el código en este plan.**
7. **No existe en el repositorio una fuente histórica de sector documentada/operativa.** Solo están documentados Yahoo Finance y XTB; Yahoo `quoteSummary` no devuelve serie histórica de sector y la captura live usa `as_of` = fecha UTC de captura, sin retrofechar (`docs/MARKET_DATA.md:55-68`, `docs/DATA_MODEL.md:257-264`, `refresh_instrument_fundamentals.py:26-65`).
8. **No hay CLI para analizar un JSON de export con el analizador de dataset.** El dry-run del importador valida el contrato de importación, pero no la cronología frente a `t0` exigida por la auditoría PIT. Esa comprobación debe hacerse manualmente sobre el JSON/evidencia antes de aplicar.

## 2. Inventario de solo lectura del estado actual

Todas las invocaciones usan `create_readonly_database()` (`SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY`, sin `ensure_migrated`; `_dia_d_sim_audit_common.py:167-198`). `--estudio` resuelve la lista LISTA ESTUDIO sin crearla y falla cerrado si falta (`_dia_d_sim_audit_common.py:119-137`).

```bash
# 2.1 Cobertura PIT contra LISTA ESTUDIO (solo lectura)
uv run --no-sync python apps/api-python/scripts/dia_d_sector_pit_dataset_watch.py \
  --t0 2026-11-02 --estudio --once --max-age-days 0 \
  --out <dir>/dataset-estudio-t0-2026-11-02.json

# 2.2 Preflight PIT (solo lectura)
uv run --no-sync python apps/api-python/scripts/dia_d_sim_pit_preflight.py \
  --t0 2026-11-02 --estudio \
  --out <dir>/preflight-estudio-t0-2026-11-02.json

# 2.3 Auditoría de integridad PIT (solo lectura)
uv run --no-sync python apps/api-python/scripts/sim_walk_pit_integrity_audit.py \
  --t0 2026-11-02 --estudio --out <dir>/pit-integrity-estudio.json
```

- **Watcher:** salida por instrumento en `perInstrument[]` (`observed`/`missing`/`future_only`, `observations`, `observationsAfterT0`, `asOf`, `retrievedAt`), más `coverage`, `missing`, `futureOnly`, `issues`, `counts`, `distribution`, `freshness`, `invalidRows`, `duplicates`, `conflicts`, `conflictSummary`. Exit `0` solo `COMPLETE`; `2` en `BLOCKED`/`NOT_STARTED`/`IN_PROGRESS` con `--once` o timeout; `1` error de argumentos. `freshness` se mide contra `today` y es **informativa** (no altera status ni exit); con `--max-age-days 0` las observaciones de noviembre salen `stale` como warning esperado. Un fallo de BD no capturado en `main` puede salir como traceback con código 1.
- **Preflight:** gaps `sector_missing`, `sector_after_t0`, `sector_provenance_missing`, `liquidity_missing`, `currency_unknown`, `currency_mixed:*`, etc. No comprueba `retrieved_at <= t0` (eso es de la auditoría de integridad).
- **Nota:** los duplicados idénticos no bloquean; los conflictos por misma clave (`(instrument_id, as_of)`) sí bloquean (`BLOCKED`, exit 2).

## 3. Requisitos de evidencia para un export histórico aceptable

Contrato verificado en `packages/py/application/src/bolsa_application/dia_d_sector_pit_import.py:39-45, 143-224` y `apps/api-python/scripts/dia_d_sector_pit_import.py:57-65`:

| Campo | Regla | Rechazo si falla |
| --- | --- | --- |
| `instrument_id` / `instrumentId` | Obligatorio; se resuelve sin distinguir mayúsculas contra `instruments.id` y se normaliza al ID canónico | `instrument_id_missing`, `instrument_unknown:<id>` |
| `as_of` / `asOf` | Fecha ISO estricta `YYYY-MM-DD`; no futura frente a `today`; `<= date(retrieved_at)` | `as_of_invalid`, `as_of_future`, `as_of_after_retrieved_at` |
| `sector` | Cadena no vacía | `sector_missing` |
| `source` | Cadena no vacía; no prohibida ni equivalente al catálogo actual | `source_missing`, `backdating_from_current_catalog_forbidden` |
| `source_reference` / `sourceReference` | Cadena no vacía; referencia verificable | `source_reference_missing` |
| `source_version` / `sourceVersion` | Cadena no vacía; edición/versión | `source_version_missing` |
| `retrieved_at` / `retrievedAt` | Fecha ISO o datetime ISO con `Z`/offset, normalizado a UTC; no futura frente a `today`; `>= as_of` | `retrieved_at_invalid`, `retrieved_at_future`, `as_of_after_retrieved_at` |

**Reglas adicionales exigidas por Gate 0 (auditoría, no por el importador):**

- Para toda fila con `as_of <= t0`: `date(retrieved_at) >= as_of` **y `date(retrieved_at) <= t0`** (`dia_d_sim_pit_audit.py:296-327`).
- `source` distinto de `unknown` y no prohibido (incluidos alias `instruments_sector`, `catalog.sector`, prefijos `instruments.sector*`; `dia_d_sim_pit_audit.py:32-59`).
- Clave única `(instrument_id, as_of)` (restricción DB `077_instrument_sector_obs.py:52-57`): existente idéntica en `(sector, source, source_reference, source_version)` → duplicado idempotente; distinta → conflicto que bloquea el lote (nunca sobrescribe). El `retrieved_at` no entra en la comparación de núcleo.
- Cobertura: al menos una observación válida `<= t0` por cada instrumento del universo LISTA ESTUDIO.

**Separación de fechas (no confundir):** `as_of` es el día de observación/clasificación según la fuente; `retrieved_at` es el instante UTC real en que el sistema recibió la información; `created_at` es el alta en BD. **El esquema no tiene campo de fecha de efectividad** (`effective_from`/`effective_to`); si la fuente publica cambios con vigencia distinta al día de observación, debe documentarse en `source_reference`/`source_version`. El docstring del CLI importador dice «conocida/efectiva según la fuente» (`dia_d_sector_pit_import.py:10`), ambigüedad documental frente al análisis, que precisa que es día de observación y no de efectividad (`dia_d_sector_pit_dataset_analysis.py:14-17`).

## 4. Fuentes candidatas (todas POR VALIDAR; no consta disponibilidad)

Ninguna fuente histórica está integrada ni certificada en el repositorio. Se listan como hipótesis con sus criterios de certificación. **No inventar filas ni declarar disponible una fuente sin artefacto verificable.**

| Candidata | Criterio de certificación | Estado |
| --- | --- | --- |
| C1. Snapshot archivado de clasificación sectorial de mercado/índice con fecha `<= 2026-11-02` | Archivo original/copia inmutable con fecha visible, hash SHA-256, taxonomía y cobertura completa del universo | POR VALIDAR |
| C2. Export histórico de proveedor de clasificación sectorial (GICS/ICB/TRBC u otro) | Entrega fechada o sellada `<= t0`, referencia de documento/registro, versión de taxonomía, mapping a IDs canónicos, cobertura completa; `retrieved_at` real `<= t0` | POR VALIDAR |
| C3. Documentación regulatoria/emisor fechada `<= t0` (registros oficiales, folletos, informes con CNAE/sector) | Documento oficial fechado `<= t0` por emisor/valor, taxonomía homogénea o mapeo documentado, URL/expediente, cobertura completa | POR VALIDAR (alto coste de revisión) |
| C4. Capturas archivadas fechadas `<= t0` de páginas de clasificación (p. ej. snapshot web archivado de `summaryProfile.sector`) | URL archivada con timestamp de captura verificable `<= t0`, contenido íntegro por instrumento, hash; el timestamp de captura debe equivaler al `retrieved_at` honesto `<= t0` | POR VALIDAR |
| Yahoo `quoteSummary` live / XTB | **No aptas** para reconstruir noviembre: sin serie histórica de sector y `as_of` = fecha UTC de captura (diciembre) | NO APTA |
| `instruments.sector` / catálogo actual | **Prohibida** (backdating no demostrable) | PROHIBIDA |

Cada export debe traer `source` externo inequívoco (nunca una variante de catálogo), `source_reference` con URL/ID/documento + fecha + hash, y `source_version` con edición y fecha de taxonomía.

## 5. Criterios operativos pendientes (siguen abiertos)

1. **Refresh reales sobre el universo completo:** medir cobertura, duplicados, conflictos y fallos con `RefreshFundamentalsBatch` (solo refresca instrumentos *stale*, por lo que no hay captura diaria garantizada). Los conflictos en refresh **no** son fail-closed (a diferencia del importador, que aborta con código 2): solo `logger.warning` + contador y el refresh puede terminar correctamente; no se persisten ni los ve el watcher porque la restricción única impide dos filas para la misma identidad y fecha (ver valoración §4.1). Un conflicto no equivale a observación histórica aceptada. Las capturas de diciembre son `future_only` para `t0=2026-11-02` y no aportan cobertura histórica. Los contadores de captura (`inserted`) representan inserciones ejecutadas, no filas finalmente confirmadas, y no deben interpretarse como persistencia confirmada; el test con rollback exterior demuestra `inserted=1` con 0 filas persistidas, lo que no invalida la atomicidad pero impide presentar el contador como observaciones persistidas. El batch con sesión compartida usa un lock global que serializa el lote completo (incluido el I/O con Yahoo), no un lock por instrumento; es una característica de rendimiento/concurrencia, no paralelismo por instrumento (ver valoración §4.4).
2. **Evolución temporal de las observaciones:** el analizador solo exige la observación más reciente `<= t0` por instrumento; no valida cambios entre fechas ni independencia de capturas. **No asumir que una captura diaria equivale a una fuente independiente**; la evidencia histórica debe ser el snapshot externo fechado. Si se requiere evolución real, harían falta observaciones con `as_of` distintos y respaldo documental por fecha.
3. **Interpretación del watcher y visibilidad de conflictos:** el informe expone detalle por fila (`invalidRows`, `duplicates`, `conflicts`, `conflictSummary`, `perInstrument`), no solo agregados; los conflictos bloquean con exit 2. Pero en BD la restricción única impide conflictos de misma clave y los conflictos de captura no se persisten: **el watcher no sustituye la auditoría PIT** (puede dar `COMPLETE` con `retrieved_at > t0`, que la auditoría rechaza).

## 6. Secuencia final cuando exista un export válido

1. **Pre-validación manual del archivo:** campos obligatorios, IDs canónicos, `as_of <= 2026-11-02`, `date(retrieved_at) >= as_of` **y `date(retrieved_at) <= 2026-11-02`**, `source` no prohibido ni `unknown`, cobertura completa del universo LISTA ESTUDIO. (Necesario porque el dry-run del importador no comprueba `retrieved_at <= t0`.)
2. **Dry-run (solo lectura, seguro):**
   ```bash
   uv run --no-sync python apps/api-python/scripts/dia_d_sector_pit_import.py \
     --input <export.json> --dry-run --out <evidencia>/import-dryrun.json
   ```
   Criterio de aceptación: exit `0`, `ok=true`, `dryRun=true`, `applied=false`, `conflicts=[]`, `rejected=[]`, y `toInsert` cubre el universo esperado. Cualquier conflicto o rechazo detiene el proceso.
3. **Importación controlada (solo con aprobación explícita, en entorno aislado; escribe en BD y ejecuta `ensure_migrated`):**
   ```bash
   uv run --no-sync python apps/api-python/scripts/dia_d_sector_pit_import.py \
     --input <export.json> --out <evidencia>/import-applied.json
   ```
   Esperar exit `0`, `ok=true`, `applied=true`; un conflicto concurrente revierte el lote entero y sale `2` con `inserted=0`.
4. **Verificación de cobertura y preflight (solo lectura):** watcher `--t0 2026-11-02 --estudio --once` → `COMPLETE` (exit 0); `dia_d_sim_pit_preflight.py --t0 2026-11-02 --estudio` → `ok=true`; `sim_walk_pit_integrity_audit.py` → `overall=PASS` (en particular G0-PIT-03 y G0-PIT-04); `sim_walk_identity_audit.py` → `PASS`.
5. **Análisis Gate 0 con doble pasada y determinismo:**
   ```bash
   uv run --no-sync python apps/api-python/scripts/dia_d_sector_pit_gate0_analyze.py \
     --t0 2026-11-02 --estudio --out-dir <evidencia>/gate0-2026-11-02
   ```
   Genera 8 JSON + 8 logs + `manifest.json`; exit `0` solo si las cuatro auditorías quedan `PASS` con hashes idénticos entre pasadas.
6. **Límite verificado:** el orquestador invoca causalidad sin `--pack` y esta queda `NOT_RUN`; el manifest no puede llegar a `PASS` con el código actual. Si la causalidad queda `NOT_RUN` porque no recibe `--pack` y `--decision-day`, el resultado global no puede ser `PASS`; ejecutar la causalidad por separado no equivale a que el orquestador haya certificado el conjunto de gates. La causalidad con `--pack <pack.json> --decision-day <D>` debe cubrirse por el procedimiento de Gate 0 o requeriría un cambio futuro fuera de este plan. Obtener datos sectoriales no basta: hay que resolver la ejecución completa de la auditoría causal antes de declarar Gate 0 superado. Hasta entonces **Gate 0 sigue NO SUPERADO**. Ningún export autoriza por sí solo el merge de la PR #132 ni la activación de AUTO/PAPER.

## 7. Restricción de alcance y conclusión

Este plan no añade código, migraciones ni complejidad al repositorio de observaciones ni a la captura PIT. Cualquier cambio futuro (p. ej. que el orquestador acepte `--pack` o que el importador use la misma lista de fuentes prohibidas que la auditoría) sería una decisión separada que no se asume aquí.

Conclusión: (1) el cierre técnico de la captura PIT queda registrado con sus matices adversariales; (2) la cobertura histórica para `t0=2026-11-02` permanece **BLOCKED** hasta disponer de una fuente con requisitos temporales y de procedencia verificables. La descarga actual de Yahoo no es solución para el histórico de noviembre y los contadores de captura no deben interpretarse como persistencia confirmada. No hay justificación para abrir otra fase, modificar el plan ni autorizar merge o activación. No se añade más complejidad al subsistema de captura.

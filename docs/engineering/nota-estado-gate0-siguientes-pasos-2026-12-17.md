# Nota de estado y siguientes pasos — Gate 0 PIT histórico (`t0 = 2026-11-02`)

- **Fecha:** 2026-12-17
- **Naturaleza:** nota documental de estado y planificación. **No implementa código ni migraciones, no ejecuta importaciones, dry-run ni migraciones, no modifica datos, campañas, hashes, ramas, PR ni gobernanza.**
- **Estado que conserva:** Gate 0 PIT histórico **BLOCKED / NO SUPERADO**; matriz maestra `0/65`; PR #132 no aprobada; Ruta B no autorizada; AUTO/PAPER no autorizado; workers `OFF`; dinero real no autorizado; activación **NO AUTORIZADA**.

---

## 1. Estado verificado de Gate 0

Fuente: `operability_runs/gate0-audit-2026-12-15/manifest.json` (evidencia histórica, no re-ejecutada en esta nota).

| Comprobación | Resultado registrado |
| --- | --- |
| `preflight-estudio` (`--t0 2026-11-02 --estudio`) | exit 2 en doble pasada con salidas idénticas; `ok=false`; **81/81** instrumentos con `sector_missing` |
| `pit-integrity-estudio` | exit 2 en doble pasada con salidas idénticas; `overall=FAIL`; `G0-PIT-01=FAIL` (`sector_missing`); `G0-PIT-PREFLIGHT=FAIL`; resto de checks PASS |
| `identity-estudio` | exit 0 en doble pasada con salidas idénticas; `overall=PASS`; `G0-PIT-10=PASS`; `G0-PIT-11=PASS` (incluye capa `research_evidence`) |
| `causality-db-estudio` | exit 2 en doble pasada con salidas idénticas; `overall=NOT_RUN`; `G0-PIT-07=PASS`; `G0-PIT-10=PASS`; `G0-PIT-02=NOT_RUN` (`sin_observaciones_sector`); `G0-PIT-09=NOT_RUN` (`pack no proporcionado`); checks estáticos `NOT_RUN` (`sin_run_id`) |
| `packCausality` | `executed=false`: no se construye pack real válido mientras falte observación sectorial PIT; no se usa pack sintético como prueba de Gate 0 |
| Veredicto del manifest | `gate0=NOT_PASSED`; `pitReal=BLOCKED`; `pr132=NOT_APPROVED`; `autoPaper=NO_ACTIVATION` |

Universo de referencia: `operability_runs/gate0-source-acquisition-2026-12-16/universe.json` (hash `c4690607d65c59e33c473f42ebeda9dba3f9e9b47053d09935001670aa5c856c`): **81/81** instrumentos de `LISTA ESTUDIO`; ISIN ausente en **81/81**.

Conclusión de estado: el `identity-estudio` PASS histórico sobre el universo ESTUDIO no desbloquea Gate 0. Gate 0 sigue bloqueado por cobertura/temporalidad PIT histórica y por la ejecución completa de la auditoría causal.

---

## 2. Condición de desbloqueo vigente (Ruta A)

Referencias: `docs/engineering/plan-certificacion-fuente-sectorial-historica-2026-12-16.md`, `docs/engineering/plan-cobertura-historica-sector-pit-gate0-2026-12-16.md`, `operability_runs/gate0-source-acquisition-2026-12-16/README.md`.

**Ruta A aprobada explícitamente el 2026-12-16.** Solo se acepta un artefacto externo verificable con **constancia de recepción real `<= t0 = 2026-11-02`** para los **81/81** instrumentos, sin retrofechar `retrieved_at`.

Requisitos del candidato:

- `source` externo y no prohibido: nunca catálogo actual, `instruments.sector`, Yahoo/XTB live, backups locales (`db-backups/`), filas sintéticas ni mezclas de taxonomías sin mapping.
- `source_reference` verificable, `source_version`, taxonomía homogénea y mapping a IDs canónicos.
- `as_of <= retrieved_at <= 2026-11-02` y unicidad `(instrument_id, as_of)`.
- Cobertura completa 81/81 y hash SHA-256 del artefacto original.
- Paquete de certificación con originales, log de obtención con fecha UTC real, procedencia, versión, mapping y checklist 81/81.
- **Firma/validación de verificador independiente.** Sin firma, el candidato sigue `POR VALIDAR`.

La **Ruta B** (timestamp de archivo/captura como ancla temporal) **no está autorizada** y no puede usarse sin decisión humana explícita documentada y verificador independiente. No se retrofecha `retrieved_at`.

Estado actual de la búsqueda: el piloto C1–C4 en `operability_runs/gate0-source-acquisition-2026-12-16/pilot.json` concluyó `NO_GO_ROUTE_A` en los cuatro canales y **0** ficheros locales de export/snapshot/captura sectorial histórica. No se construyó paquete de certificación ni se ejecutó importación o dry-run.

---

## 3. Bloqueos que deben resolverse para declarar Gate 0 superado

1. **Cobertura histórica PIT 81/81:** falta un artefacto con recepción real verificable `<= 2026-11-02` y validación independiente. Obtener datos actuales (diciembre de 2026) no sirve para `t0=2026-11-02`.
2. **Causalidad `G0-PIT-09` en el orquestador:** `apps/api-python/scripts/dia_d_sector_pit_gate0_analyze.py` invoca `sim_walk_causality_audit.py` con `--t0/--estudio` y sin `--pack` (líneas ~276-288); en esa modalidad `G0-PIT-09` queda `NOT_RUN` y el manifest sale `NOT_PASSED` con código 2 (líneas ~338-357). Si la causalidad queda `NOT_RUN`, el resultado global no puede ser `PASS`. Obtener datos sectoriales no basta: hay que resolver la ejecución completa de la auditoría causal (`--pack <pack.json> --decision-day <D>` por el procedimiento de Gate 0, o un cambio futuro separado que no se autoriza aquí).
3. **Comprobaciones que el dry-run no cubre:** `dia_d_sector_pit_import.py --dry-run` no comprueba `retrieved_at <= t0`; la cronología debe pre-validarse manualmente sobre el JSON/evidencia antes de aplicar. Además, la lista de fuentes prohibidas del importador es más laxa que la de la auditoría (`instruments.sector*` y alias); usar un nombre de fuente externo inequívoco y distinto de los nombres prohibidos.
4. **Identidades pendientes del universo:** ver §4.
5. **Gobernanza:** PR #132 no aprobada; cualquier importación controlada, cambio de código/migración o activación requiere aprobación explícita separada.

---

## 4. Identidad del universo: colisiones `BBVA` y `SAN`

Fuente: `operability_runs/gate0-source-acquisition-2026-12-16/README.md` y `universe.json`. Las colisiones se conservan **sin fusionar por ticker**.

- **`SAN`**:
  - `cmvqgdwcp0000xn4gvuf7pqvl` (`SAN.MC`, Banco Santander, BME).
  - `a602b52b7b3a4c2486b0e6c60` (`SAN.PA`, Euronext Paris, `country=FR`, `exchange=UNKNOWN`, nombre interno `SAN`).
  - No mapear por el ticker `SAN` solo; confirmar documentalmente el emisor de `SAN.PA` con fuente externa.
- **`BBVA`**:
  - `cmvqgdwcw0001xn4gctx3pvn0` (`BBVA.MC`, BME, ES).
  - `fe401049c989432dbae2ec3bd` (`yahoo_symbol=BBVA`, `exchange=NYQ`, `country=US`, `currency=EUR`, nombre `Banco Bilbao Vizcaya Argentaria, S.A.`).
  - El instrumento `NYQ` permanece bloqueado a la espera de confirmación externa de identidad (`mappingBlockedPendingIdentityConfirmation: true`); no se ha establecido equivalencia con `BBVA.MC` (`mappingBlockedPendingIdentityConfirmation: false`). Posible listado duplicado/ADR con metadatos internos inconsistentes.

Cualquier confirmación de identidad es documental y externa; no se resuelve fusionando por ticker ni alterando artefactos históricos o sus hashes.

---

## 5. Procedimiento futuro documentado (no ejecutado en esta nota)

Secuencia prevista por los planes vigentes. **Todo lo siguiente queda sujeto a candidato certificado y aprobaciones separadas; no se ha ejecutado ningún paso.**

1. **Obtener candidato bajo Ruta A** con recepción real verificable `<= 2026-11-02` para 81/81 y documentación de procedencia.
2. **Paquete de certificación del candidato:** originales, log de obtención con fecha UTC real, SHA-256, procedencia, versión, mapping, checklist 81/81, JSON de importación válido y firma de verificador independiente. Sin firma permanece `POR VALIDAR`.
3. **Pre-validación manual del archivo:** campos obligatorios, IDs canónicos, `as_of <= 2026-11-02`, `date(retrieved_at) >= as_of` y `date(retrieved_at) <= 2026-11-02`, `source` no prohibido ni `unknown`, claves únicas y cobertura completa del universo LISTA ESTUDIO.
4. **Dry-run de solo lectura** del importador (nunca sin `--dry-run` para inspección: sin `--dry-run` ejecuta `ensure_migrated()` y escribe en BD, según `apps/api-python/scripts/dia_d_sector_pit_import.py:91-107`):

   ```bash
   uv run --no-sync python apps/api-python/scripts/dia_d_sector_pit_import.py \
     --input <export.json> --dry-run --out <evidencia>/import-dryrun.json
   ```

   Resultado esperado descrito en el plan: `exit 0`, `ok=true`, `dryRun=true`, `applied=false`, `conflicts=[]`, `rejected=[]` y cobertura esperada. Debe guardarse la salida y su hash. El dry-run no sustituye la pre-validación cronológica del paso 3.

5. **Importación controlada solo con aprobación explícita aparte** y en entorno aislado; no se ejecuta aquí ni se autoriza por esta nota. No usar `bolsa_v1` para pruebas destructivas ni para la auditoría.

6. **Verificación read-only posterior** (sin migraciones, sin escritura; solo cuando proceda tras la importación aprobada):

   ```bash
   uv run --no-sync python apps/api-python/scripts/dia_d_sector_pit_dataset_watch.py \
     --t0 2026-11-02 --estudio --once --out <evidencia>/dataset-estudio-t0-2026-11-02.json
   uv run --no-sync python apps/api-python/scripts/dia_d_sim_pit_preflight.py \
     --t0 2026-11-02 --estudio --out <evidencia>/preflight-estudio-t0-2026-11-02.json
   uv run --no-sync python apps/api-python/scripts/sim_walk_pit_integrity_audit.py \
     --t0 2026-11-02 --estudio --out <evidencia>/pit-integrity-estudio.json
   uv run --no-sync python apps/api-python/scripts/sim_walk_identity_audit.py \
     --t0 2026-11-02 --estudio --out <evidencia>/identity-estudio.json
   uv run --no-sync python apps/api-python/scripts/dia_d_sector_pit_gate0_analyze.py \
     --t0 2026-11-02 --estudio --out-dir <evidencia>/gate0-2026-11-02
   ```

   Resultados esperados a verificar: watcher `COMPLETE` (exit 0); preflight `ok=true`; `sim_walk_pit_integrity_audit.py` `overall=PASS` (en particular `G0-PIT-03`/`G0-PIT-04`); `sim_walk_identity_audit.py` `overall=PASS`; orquestador en doble pasada con salidas idénticas y `manifest.json` en `PASS`.

7. **Causalidad en el orquestador:** mientras `dia_d_sector_pit_gate0_analyze.py` invoque causalidad sin `--pack`/`--decision-day`, el manifest no puede llegar a `PASS`. La causalidad con `--pack <pack.json> --decision-day <D>` debe cubrirse por el procedimiento de Gate 0, o requeriría un cambio futuro separado no autorizado en este acto. Ejecutar la causalidad por separado no equivale a que el orquestador haya certificado el conjunto de gates.

8. **Evidencia:** persistir salidas/logs/hashes en una campaña o directorio nuevo, sin sobrescribir evidencias históricas (`operability_runs/gate0-audit-2026-12-15/` y campañas existentes son inmutables).

---

## 6. Qué no se ha hecho y gobernanza

- No se ejecutaron importaciones, migraciones, dry-runs, capturas, refresh ni cambios de datos.
- No se modificó código, esquema, configuración, workflows, tests, campañas, hashes, `PROJECT_STATE.md`, ramas ni PR #132.
- No se autoriza Ruta B, AUTO/PAPER, workers ni dinero real.
- Gate 0 PIT histórico permanece **BLOCKED / NO SUPERADO**; matriz maestra `0/65`; PR #132 no aprobada; activación **NO AUTORIZADA**.

## 7. Referencias

- `operability_runs/gate0-audit-2026-12-15/manifest.json`
- `operability_runs/gate0-source-acquisition-2026-12-16/README.md`, `universe.json`, `pilot.json`
- `docs/engineering/plan-certificacion-fuente-sectorial-historica-2026-12-16.md`
- `docs/engineering/plan-cobertura-historica-sector-pit-gate0-2026-12-16.md`
- `docs/engineering/dictamen-consolidado-captura-pit-gate0-2026-12-16.md`
- `docs/engineering/valoracion-cierre-tecnico-captura-pit-2026-12-16.md`
- `docs/engineering/auditoria-maestra-auto-2026-12-16.md`

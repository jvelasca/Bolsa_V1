# Plan de certificación de fuente sectorial histórica para Gate 0 (`t0 = 2026-11-02`)

- **Fecha:** 2026-12-16
- **Naturaleza:** plan de solo lectura / documental. **No importa datos, no escribe en base de datos, no modifica código, migraciones, tests, configuración ni campañas de validación.** No autoriza merge de PR #132 ni activación AUTO/PAPER.
- **Referencia:** [`plan-cobertura-historica-sector-pit-gate0-2026-12-16.md`](./plan-cobertura-historica-sector-pit-gate0-2026-12-16.md), [`dictamen-consolidado-captura-pit-gate0-2026-12-16.md`](./dictamen-consolidado-captura-pit-gate0-2026-12-16.md), [`auditoria-maestra-auto-2026-12-16.md`](./auditoria-maestra-auto-2026-12-16.md) y campaña `auto-rev-2026-12-16-002` (`BLOCKED`).
- **Referencia cruzada (2026-12-20):** la política de evidencia PIT del estudio por valor ACS (`t0=2021-12-18`) se registra en [`decision-politica-evidencia-pit-estudio-2026-12-20.md`](./decision-politica-evidencia-pit-estudio-2026-12-20.md). Esa decisión se limita al estudio por valor y **no reabre ni modifica Gate 0** (`t0=2026-11-02`): Ruta A aprobada, Ruta B no autorizada y `dia_d_sim_pit_audit.py` sin cambios.

## 1. Situación de partida

- Hoy es **2026-12-16**; la fecha de referencia del Gate 0 es **`t0 = 2026-11-02`**.
- La auditoría PIT exige, para toda fila con `as_of <= t0`, `date(retrieved_at) >= as_of` **y `date(retrieved_at) <= t0`** (`packages/py/application/src/bolsa_application/dia_d_sim_pit_audit.py:296-352`, códigos `sector_retrieved_after_t0` y `sector_retrieved_after_t0_selected`).
- El universo es **LISTA ESTUDIO: 81 instrumentos, 81 EUR, 81/81 sin sector PIT** (`operability_runs/gate0-audit-2026-12-15/preflight-estudio-pass1.json`, `sector_missing` en los 81).
- En el preflight aparecen tickers repetidos con distinto `instrumentId` (`SAN` y `BBVA`), que deben resolverse documentalmente antes de cualquier mapping por símbolo.
- No existe en el repositorio ni en la evidencia revisada una fuente sectorial histórica verificable (C1–C4 `POR_VALIDAR`, búsqueda de export/snapshot: `0` ficheros).
- Yahoo `quoteSummary` live y XTB no devuelven serie histórica de sector y usan fecha UTC de captura; `instruments.sector` y el catálogo actual están prohibidos (`FORBIDDEN_SECTOR_SOURCES`). Los backups locales `db-backups/` (último 2026-10-29) contienen catálogo interno, por lo que tampoco son fuente externa válida ni deben restaurarse para este fin.

**Consecuencia temporal:** cualquier descarga o captura obtenida hoy tiene fecha real de recepción (diciembre de 2026) posterior a `t0 = 2026-11-02`. Un `retrieved_at` de noviembre solo sería conforme si se demuestra que el artefacto se recibió realmente antes de `t0`; retrofechar `retrieved_at` está prohibido.

## 2. Dos rutas de política de temporalidad

### Ruta A — Recepción real `<= 2026-11-02` (estricta, alineada con la auditoría vigente)

- Solo se acepta un artefacto con **constancia verificable de recepción real antes del 2026-11-02**: correo o entrega de proveedor con acuse y cabeceras, descarga fechada/registro de archivo, documento oficial con expediente y fecha, o un snapshot archivado cuya captura fuera anterior a `t0` y cuya fecha de obtención real por el proyecto también sea anterior a `t0`.
- Requisitos: cobertura 81/81, taxonomía homogénea, `source` externo no prohibido, `source_reference` verificable, `source_version`, hash SHA-256, `as_of <= retrieved_at <= t0`, clave única `(instrument_id, as_of)`.
- `retrieved_at` es la fecha real de recepción; una captura archivada descargada hoy no cumple esta ruta.
- Si no existe ningún artefacto con esas características, **Gate 0 para `t0 = 2026-11-02` permanece `BLOCKED` de forma estructural** y no debe reabrirse con datos actuales ni con fechas de captura retroactivas.

### Ruta B — Regla de evidencia archivada con timestamp verificable `<= t0`

- Solo viable si una decisión humana explícita y un verificador independiente definen, como regla documentada, que el **timestamp de captura de un archivo inmutable `<= t0`** (por ejemplo C1: snapshot archivado de clasificación sectorial; C4: capturas web archivadas por valor con timestamp verificable) constituye el ancla temporal válida del dato, registrando por separado la fecha real de descarga/importación.
- Esta regla **contradice la exigencia literal actual `date(retrieved_at) <= t0`** de `dia_d_sim_pit_audit.py`; aplicarla requeriría aprobación humana explícita y, en su caso, un cambio futuro de código/auditoría fuera de este plan.
- Debe quedar registrada como decisión de política, no como dato: nunca se cambia el valor de `retrieved_at` para simular cumplimiento. El campo `retrieved_at` seguiría siendo la fecha real de recepción salvo que la regla aprobada defina otro tratamiento documentado.

**Recomendación:** mantener la **Ruta A** como criterio por defecto, por coherencia con la auditoría vigente y con el principio de no retrofechar. Solo considerar la Ruta B si existe una decisión humana expresa que documente la equivalencia entre timestamp de archivo inmutable y ancla temporal PIT y un verificador independiente que la respalde. Sin decisión explícita, ningún candidato se evalúa como importable y Gate 0 sigue `BLOCKED`.

**Decisión registrada (2026-12-16):** **Ruta A aprobada explícitamente** por el responsable de la revisión. Se exige recepción real verificable `<= 2026-11-02`; un snapshot o captura descargada hoy no es importable, no se retrofecha `retrieved_at` y, si no aparece un artefacto con constancia de recepción anterior a `t0`, Gate 0 permanece `BLOCKED` de forma estructural. La Ruta B queda **no autorizada**.

## 3. Secuencia de trabajo

1. **Decisión de política (esta tarea):** registrar A o B con responsable y fecha. Sin esta decisión no se evalúa ningún candidato como importable.
2. **Congelar universo y cruce de identidades (solo lectura):** partir de los 81 instrumentos de `preflight-estudio-pass1.json`; enriquecer con `symbol`, `name`, `isin`, `exchange`, `country` desde la BD de desarrollo en sesión READ ONLY; resolver las duplicidades `SAN`/`BBVA`; persistir `operability_runs/gate0-source-acquisition-2026-12-16/universe.json` con hash SHA-256.
3. **Pilotar canales C1–C4 con muestra de 5 valores:**
   - C2 (preferente): export fechado de proveedor de clasificación (ICB/STOXX, BME, GICS/TRBC de pago) con justificante de entrega `<= t0`, versión de taxonomía y mapping a IDs canónicos.
   - C1: snapshot inmutable archivado de clasificación sectorial de índice/mercado con fecha visible `<= t0`, URL/ID de archivo y hash.
   - C4: capturas web archivadas por valor con timestamp verificable `<= t0` (solo si se aprueba la Ruta B); disponibilidad en muestra de 5 y cobertura exigida 81/81 con taxonomía homogénea.
   - C3: documentación regulatoria/emisor fechada, solo como contingencia por alto coste.
   - Descartar Yahoo/XTB live, catálogo actual, backups, filas sintéticas y mezclas de taxonomías sin documentar.
   - Si ningún canal supera el piloto, cerrar con Gate 0 `BLOCKED` sin añadir pruebas genéricas.
4. **Paquete de certificación del candidato:** originales, log de obtención con fecha UTC real, SHA-256, procedencia, versión, mapping y checklist 81/81; JSON de importación según el contrato de `dia_d_sector_pit_import.py`; pre-validación manual de `as_of <= retrieved_at <= t0`, `source` no prohibido, claves únicas y cobertura; firma de verificador independiente. Sin firma, el candidato sigue `POR VALIDAR`.
5. **Solo con candidato certificado y aprobación aparte:** secuencia de `plan-cobertura-historica-sector-pit-gate0-2026-12-16.md` §6 (dry-run, importación controlada en BD aislada, watcher/preflight/auditoría de integridad/identidad). Mantener abierto el bloqueo del orquestador de causalidad (`--pack`/`--decision-day`): un export sectorial válido no basta por sí solo para declarar Gate 0 superado.
6. **Cierre documental:** registrar avances solo en documentación/evidencia nueva, sin tocar `validation_campaigns/auto-rev-2026-12-16-001` ni `-002`.

## 3.1 Resultado de la ejecución del plan (2026-12-16)

- **Universo congelado:** `operability_runs/gate0-source-acquisition-2026-12-16/universe.json` (SHA-256 `c4690607d65c59e33c473f42ebeda9dba3f9e9b47053d09935001670aa5c856c`): 81/81 instrumentos encontrados en lectura READ ONLY, ISIN ausente en 81/81, colisiones de ticker `SAN` y `BBVA` documentadas sin fusión por ticker.
- **Piloto C1–C4:** `operability_runs/gate0-source-acquisition-2026-12-16/pilot.json` (SHA-256 `c4c25bba69ef82c9be4de4604389e756a1cc7257e57f76b4ee683b054d22d73f`): los cuatro canales dan `NO_GO_ROUTE_A`; 0 ficheros de export/snapshot/captura localizados; descartados Yahoo/XTB live, catálogo actual, backups, sintéticos y mezclas sin mapping.
- **Consecuencia:** no se construyó paquete de certificación de candidato y no se ejecutaron dry-run ni importación. Gate 0 PIT histórico permanece `BLOCKED / NO SUPERADO`. Detalle en `operability_runs/gate0-source-acquisition-2026-12-16/README.md`.

## 3.2 Observación documental y límites de la verificación independiente (2026-12-16)

- **Precisión sobre BBVA:** la colisión de ticker `BBVA` conserva ambos instrumentos separados por identidad. El instrumento `NYQ` (`fe401049c989432dbae2ec3bd`) permanece bloqueado a la espera de confirmación externa de identidad (`mappingBlockedPendingIdentityConfirmation: true`); no se ha establecido equivalencia con `BBVA.MC` (`cmvqgdwcw0001xn4gctx3pvn0`, `mappingBlockedPendingIdentityConfirmation: false`). Es una observación documental que no altera los artefactos históricos ni sus hashes y no cambia el `NO_GO` de Ruta A ni el resultado de Gate 0 (`BLOCKED`).
- **Límites de la revisión:** esta verificación no acredita la situación actual de PostgreSQL, la disponibilidad actual de fuentes externas C1–C4 ni el estado actual de PR #132 en GitHub. Tampoco se reabre la campaña ni se repiten las comprobaciones.
- **Estado consolidado:** Ruta A aprobada como criterio; Ruta B no autorizada; Gate 0 `BLOCKED`; campaña 001 `FAIL` histórico; campaña 002 `BLOCKED`; requisitos cerrados 0/65; PR #132 no aprobada según la evidencia existente; AUTO/PAPER sin autorización; workers `OFF`.

## 4. Estado que se conserva

| Criterio | Estado |
| --- | --- |
| Campaña 001 | FAIL histórico |
| Campaña 002 | BLOCKED |
| Requisitos cerrados | 0/65 |
| Scripts AUTO | 0/21 |
| Documentos AUTO | 0/16 |
| Gate 0 PIT histórico | BLOCKED |
| PR #132 | No aprobada |
| Aceptación técnica | No concedida |
| Aceptación operativa | No concedida |
| Activación AUTO/PAPER | No autorizada |
| Workers | OFF |

# Decisión de política de evidencia PIT para el estudio DÍA-D por valor (ACS)

- **Fecha:** 2026-12-20
- **Estado:** aprobada para ejecutar la adquisición e importación controlada de evidencia del estudio ACS.
- **Alcance:** únicamente el estudio DÍA-D por valor `ACS` (`instrument_id` canónico `cmvqgdwd80007xn4gqshq1me7`, `symbol=ACS`, `exchange=BME`), modo walk-forward `B`, ventana solicitada `2021-12-18`..`2026-12-18`.
- **Plan de referencia:** [`desbloqueo_pit_estudio_acs_9ecb1555.plan.md`](../../.cursor/plans/desbloqueo_pit_estudio_acs_9ecb1555.plan.md) (no modificado).
- **Contexto previo:** certificado `NOT_CERTIFIED` de 2026-12-20 (`docs/engineering/evidence/dia-d-estudio-2026-12-19/certificado-estudio-dia-d-2026-12-20.md`), con causas `pit_sector_missing:ACS` y ausencia de vintages FA con `availableAt` verificable.

## 1. Decisión

Para el estudio por valor se adopta una política de evidencia **anclada en las fechas verificables de la fuente oficial**:

1. **Sector:** `as_of` es la fecha de referencia/efectividad de la clasificación contenida en un documento oficial gratuito fechado `<= 2021-12-18` (por ejemplo, informe oficial de la CNMV o clasificación sectorial BME). El documento debe declarar la taxonomía y su versión/ejercicio.
2. **FA:** `availableAt` es la fecha oficial de publicación/depósito del informe financiero anual en la CNMV (o la fecha de publicación de la fuente oficial que corresponda). Se aplica el corte de fin de jornada UTC ya implementado en `filter_statement_rows` (disponible si el instante UTC es anterior a las 00:00 UTC del día siguiente a `D`).
3. **Recepción real:** `retrieved_at` (sector) y `capturedAt` del pack (FA) registran la fecha/hora UTC real de obtención en 2026. **Nunca se retrofecha** ni se sustituyen valores de un vintage antiguo manteniendo su fecha.

## 2. Límites y no sustitución

- No se usa el catálogo actual (`instruments.sector`), ni Yahoo live, ni XTB, ni backups locales, ni capturas sin fecha verificable, ni fechas inferidas desde la base local.
- Las filas legacy `fa_statement_pack_v1` sin `availableAt` no acreditan disponibilidad histórica y no se usan para reconstruir FA as-of; se conservan intactas y los vintages nuevos se incorporan como `fa_statement_pack_v2` mediante `merge_statement_packs`.
- Si un periodo tiene revisión/re-expresión, se conserva como vintage separado con su propia fecha de publicación y contenido. Nunca se sobrescribe un vintage existente ni se deduplica contra filas legacy sin disponibilidad.
- No se fabrican huecos: si la fuente oficial no cubre el primer día de la ventana (`2021-12-18`) o un Estado no tiene fecha oficial `<= D`, ese día queda como `fa_pit_missing` y el estudio permanece `NOT_CERTIFIED`. Solo con autorización aparte se estudiaría un tramo real reducido declarando solicitado vs. simulado.

## 3. Relación con Gate 0 (sin reabrirla)

- Esta decisión **no reabre ni modifica Gate 0** para `t0 = 2026-11-02` establecido en `docs/engineering/plan-certificacion-fuente-sectorial-historica-2026-12-16.md`: la **Ruta A** sigue siendo el criterio de Gate 0 y la **Ruta B** sigue no autorizada.
- El script `dia_d_sim_pit_audit.py` (Gate 0) exige `date(retrieved_at) <= t0`; aplicado a un `t0` histórico como `2021-12-18`, rechazaría con `sector_retrieved_after_t0` una observación obtenida realmente en 2026. Por eso **no es el contrato de certificación de este estudio** y **no se debilita ni se modifica**.
- El contrato de certificación del estudio es `study_run_is_certifiable` (`packages/py/application/src/bolsa_application/dia_d_study_feedback.py`), que exige `sectorAsOf <= t0` en `bindingContext`, ausencia de huecos invalidantes (`pit_sector_missing`, `fa_pit_missing`, etc.), `qualityGate.passed=true` y curva diaria completa.

## 4. Criterios de aceptación y rechazo

### 4.1 Evidencia sectorial

- **Aceptar:** documento oficial gratuito (CNMV/BME/registro) fechado `<= 2021-12-18`; clasificación explícita de ACS; taxonomía y versión/periodo; original descargado, URL y página/tabla de referencia, SHA-256 y log de obtención con fecha UTC real; mapping al `instrument_id` canónico; `source` externo no prohibido (no `instruments.sector` ni equivalentes); `as_of <= retrieved_at`; `source_reference` y `source_version` no vacíos.
- **Rechazar:** documentos sin fecha verificable, clasificación inferida, catálogo actual, Yahoo live, fuentes prohibidas por `FORBIDDEN_SECTOR_SOURCES`, `retrieved_at` retrofechado o `as_of > retrieved_at`.

### 4.2 Vintages FA

- **Aceptar:** informe financiero anual oficial de CNMV (IFA) para cada ejercicio, con fecha oficial de publicación; original descargado, URL oficial, SHA-256 y log de obtención real; filas `fa_statement_pack_v2` con `endDate`, `availableAt` obligatorio y posterior a `endDate`, `availableAtSource` explícito distinto de `first_capture`, procedencia y valores extraídos del informe oficial; importador fail-closed con dry-run/aplicación y `merge_statement_packs`.
- **Rechazar:** filas sin `availableAt`, `availableAt <= endDate`, fechas futuras, fuente prohibida, claves `(tipo, endDate, availableAt)` duplicadas con contenido distinto (conflicto), o cualquier lote con conflictos/rechazos (bloqueo completo, cero escrituras).

## 5. Identidad y ventana congeladas

- `instrument_id`: `cmvqgdwd80007xn4gqshq1me7`; `symbol`: `ACS`; `exchange`: `BME`.
- Ventana solicitada: `t0=2021-12-18`, `t1=2026-12-18` (modo `B`, `seed=0`, `initialCapital=100000`, `slippageBps=5`, `preset=sma_crossover`, `computeContrast=false`).
- Sesiones reales de negociación de ACS dentro de la ventana según barras diarias en PostgreSQL local: **1279 sesiones**, primera **2021-12-20**, última **2026-12-18**.
- Serializable congelado: [`ventana-sesiones-acs-2021-12-18_2026-12-18.json`](./evidence/dia-d-estudio-2026-12-19/politica-pit-2026-12-20/ventana-sesiones-acs-2021-12-18_2026-12-18.json) (incluye lista completa de fechas y SHA-256 de la lista unida por saltos de línea). Las barras previas a `t0` en la BD son 766 (765 sesiones válidas según el preflight previo).

## 6. Salvaguardas de gobernanza

- PR #133 permanece abierta y **sin fusionar**; `main` no se modifica.
- `activationAllowed=false`; workers AUTO/PAPER/SIM real apagados; solo dinero virtual; sin trading real.
- Sin migraciones de esquema ni bump de versión por esta política.
- Si la evidencia oficial no permite cubrir la ventana completa sin fabricar fechas, el veredicto sigue siendo `NOT_CERTIFIED`.

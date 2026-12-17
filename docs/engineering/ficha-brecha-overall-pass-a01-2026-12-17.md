# Ficha de brecha — criterio `overall=PASS` de A-01 y capa `bindings`

- **Fecha:** 2026-12-17
- **Requisito:** `A-01` (identidad canónica consistente en todos los subsistemas; casing, colisiones y ambigüedad fail-closed).
- **Naturaleza:** ficha documental para fundamentar una futura decisión de gobernanza. **No implementa código ni migraciones, no crea tablas ni datos, no modifica la matriz y no aplica cierres.**
- **Estado que conserva:** `A-01` sin cierre formal; matriz maestra `0/65`; `closureApplied=false`; Gate 0 `BLOCKED`; PR #132 no aprobada; Ruta B no autorizada; AUTO/PAPER no autorizado; workers `OFF`; dinero real no autorizado.

---

## 1. Criterio literal de cierre de A-01

La matriz maestra (`docs/engineering/auditoria-maestra-auto-2026-12-16.md`, fila `A-01`) exige:

> `auto_identity_audit.py` read-only con JSON reproducible y `overall=PASS`; falla cerrada ante identidad ausente/ambigua; suites de identidad PG PASS en BD aislada.

La ficha de la campaña `validation_campaigns/auto-wave1-a01-h-iso-02-2026-12-17/checks/REQ-A-01-H-ISO-02.json` añade la exigencia de «modo `--db` con capas reales y fallo cerrado ante capas no medidas».

Por tanto, acreditar `H-A01-ISO-02` (validación de URL y comparación exacta de base) o ejecutar correctamente la CLI en modo fail-closed **no satisface por sí solo** el criterio literal de `overall=PASS`.

---

## 2. Implementación actual de la CLI

- CLI: `apps/api-python/scripts/auto_identity_audit.py`.
- Motor puro: `packages/py/application/src/bolsa_application/auto_identity_audit.py` (`audit_auto_identity`).
- Aislamiento PostgreSQL: `packages/py/infrastructure/src/bolsa_infrastructure/database/audit_pg.py`.
- Envoltorio y `evidenceHash`: `apps/api-python/scripts/_auto_audit_common.py`.

La CLI admite dos fuentes: fixtures herméticos (`--fixtures`, sintéticos etiquetados) y `--db` (base aislada, transacción READ ONLY, sin migraciones). La salida es un JSON envuelto y determinista con `evidenceHash`, `generatedAtUtc`, `code.sha` y `code.dirty`. El código de salida es `0` solo si `overall == PASS` y `2` en cualquier otro caso.

El motor emite tres checks:

- `AUTO-ID-01`: catálogo de instrumentos (presencia, `instrumentId` único, duplicados por casing, colisiones de ticker conservadas).
- `AUTO-ID-02`: referencias a `instrumentId` canónico en todas las capas AUTO y estado declarado de cada capa.
- `AUTO-ID-03`: coherencia de referencias cruzadas entre capas.

La agregación es fail-closed: `overall=PASS` solo si **todos** los checks son `PASS`.

---

## 3. Capas AUTO y estado en la base aislada vacía

`AUTO_IDENTITY_LAYERS` declara 14 capas (`packages/py/application/src/bolsa_application/auto_identity_audit.py`):

| # | Capa | Fuente en modo `--db` (`_load_db_snapshot`) | Estado declarado en base aislada vacía | Filas observadas |
| ---: | --- | --- | --- | ---: |
| 1 | `ohlcv` | `OhlcvBarRow.instrument_id` distinto | `measured` | 0 |
| 2 | `sectorObservations` | `InstrumentSectorObservationRow` (`instrument_id`, `as_of`) | `measured` | 0 |
| 3 | `trials` | `ResearchTrialRow` (`id`, `instrument_id`, `hypothesis_id`) | `measured` | 0 |
| 4 | `proposals` | `EstudioDailyProposalRow` (`id`, `instrument_id`, `symbol`, `decision_id`) | `measured` | 0 |
| 5 | `candidates` | `StrategyCandidateRow` (`id`, `instrument_id`) | `measured` | 0 |
| 6 | `versions` | `StrategyVersionRow` (`id`, `candidate_id`, `instrument_id`) | `measured` | 0 |
| 7 | `journal` | `DecisionJournalEntryRow` (`decision_id`, `instrument_id`, `event_type`) | `measured` | 0 |
| 8 | `reservations` | `PortfolioReservationRow` (`reservation_id`, `instrument_id`, `exit_order_id`) | `measured` | 0 |
| 9 | `pendingOrders` | `PendingOrderRow` (`id`, `instrument_id`, `symbol`) | `measured` | 0 |
| 10 | `exits` | `AutoExitOrderRow` (`exit_order_id`, `instrument_id`, `reservation_id`) | `measured` | 0 |
| 11 | `transactions` | `TransactionRow` (`id`, `instrument_id`) | `measured` | 0 |
| 12 | `fills` | `SimFillFinanceContextRow` (`execution_id`, `instrument_id`, `cycle_id`, `strategy_version_id`) | `measured` | 0 |
| 13 | `evidences` | `ResearchEvidenceRow` (`id`, `instrument_id`, `trial_id`) | `measured` | 0 |
| 14 | `bindings` | Sin tabla/columna durable de bindings en el esquema actual; la lista se devuelve vacía | **`unavailable`** | 0 |

Estados admitidos por contrato: `measured`, `empty`, `unavailable`. El código de `_load_db_snapshot()` asigna `unavailable` únicamente a `bindings` y `measured` al resto; no existe una fuente durable de bindings en el esquema actual. Una capa `unavailable` emite el issue `identity_layer_unavailable:{layer}` y no puede aparentar PASS por estar vacía.

---

## 4. Por qué las ejecuciones actuales terminan en `overall=FAIL`

En la base aislada `bolsa_v1_audit_a01` vacía (migrada, sin catálogo ni filas de negocio) registrada en la campaña `auto-wave1-a01-h-iso-02-2026-12-17`:

1. `instruments` está vacío → `identity_catalog_empty` → `AUTO-ID-01` = `FAIL`.
2. `bindings` se declara `unavailable` → `identity_layer_unavailable:bindings` → `AUTO-ID-02` = `FAIL`.
3. Las otras 13 capas están `measured` con 0 filas; no emiten issue por estar vacías en el estado `measured`.
4. `AUTO-ID-03` = `PASS` al no haber filas con referencias cruzadas que evaluar.
5. Agregación: al existir dos checks `FAIL`, `overall` = `FAIL` y la CLI devuelve exit code `2`.

Esto coincide con los artefactos de la campaña: `overall=FAIL`, `issues=["identity_catalog_empty","identity_layer_unavailable:bindings"]`, `evidenceHash` `sha256:b83fb994557f47d5a5252d9e18b1fab734362f24bb61856e68fc414236691747` (idéntico en run 1 y run 2) y `code.sha=1a4248c3...`, `dirty=false`.

Este `FAIL` es **comportamiento fail-closed esperado**, no un PASS de `A-01` y no contradice el PASS técnico provisional de `H-A01-ISO-02`. La CLI no tiene hoy forma de emitir `overall=PASS` en modo `--db` contra el esquema actual, porque `bindings` siempre será `unavailable` con independencia de los datos que se siembren en las otras capas.

---

## 5. Qué haría falta para satisfacer el criterio literal

Para que una ejecución de `auto_identity_audit.py --db` sobre base aislada pueda emitir `overall=PASS`, se necesita simultáneamente:

1. **Base aislada preparada** (distinta de `bolsa_v1`, por ejemplo `bolsa_v1_audit_a01`) con esquema migrado y datos de prueba controlados, sin usar datos operativos ni dinero real.
2. **Catálogo canónico poblado** con `instrumentId` únicos y sin duplicados por casing, de modo que `AUTO-ID-01` sea `PASS` y se conserven separadas las colisiones de ticker.
3. **Las 14 capas con estado válido y medido**, incluidas referencias canónicas y referencias cruzadas consistentes (`exits` ↔ `reservations`, `evidences` → `trials`, `versions` → `candidates`, `bindings` → `evidences`, etc.), de modo que `AUTO-ID-02` y `AUTO-ID-03` sean `PASS`.
4. **Una fuente durable para `bindings`** (tabla/columnas o mecanismo aprobado equivalente) que permita declarar la capa `measured` en lugar de `unavailable`. **Esto hoy no existe en el esquema actual** y requeriría un cambio de código/migración autorizado de forma separada, con pruebas y evidencia propias; no se ha realizado en este acto.
5. **Ejecución read-only con evidencia reproducible**: `AUTO_AUDIT_PG_DATABASE_URL` apuntando a la base aislada, sin `DATABASE_URL` en el proceso del CLI, salida JSON con `overall=PASS`, exit code `0`, `code.sha` y `dirty=false`, `evidenceHash` reproducible y persistido con hash.

La vía de fixtures sintéticos no sustituye el criterio de suites/ejecución sobre base aislada que fija la matriz. Tampoco el `overall=FAIL` sobre base vacía puede presentarse como PASS ni como cumplimiento del criterio literal.

---

## 6. Ficha para decisión de gobernanza (no aplicada)

| Punto | Estado / pregunta | Decisión |
| --- | --- | --- |
| Criterio literal `overall=PASS` | La matriz lo exige expresamente. Hoy no se cumple en modo `--db` por catálogo vacío y `bindings` no disponible. | Mantener el criterio sin cambios hasta decisión expresa. |
| Capa `bindings` sin fuente durable | El esquema actual no permite declararla `measured`; el código la marca `unavailable` para fallar cerrado. | ¿Se autoriza en el futuro un cambio de código/migración para modelar bindings durables y su validación en BD aislada? Cualquier autorización sería un acto separado, con pruebas y evidencia. |
| Posible ajuste del criterio | Aceptar `unavailable` como no bloqueante o reformular el criterio implicaría modificar el requisito y el protocolo de cierre. | No se propone ni se aplica de forma implícita; requeriría decisión humana documentada conforme a `docs/engineering/protocolo-revision-aceptacion-auto-2026-12-16.md` §6. |
| Estado de `A-01` mientras tanto | Criterio no demostrado; evidencia actual: FAIL fail-closed en base aislada vacía; cobertura transversal de las 14 capas no evidenciada con datos reales/aislados. | Mantener `A-01` **sin cierre formal**, `NO CERRADO`, matriz `0/65`, `closureApplied=false`. |
| Evidencia a aportar si se autoriza el trabajo futuro | Migración/modelo de `bindings`, pruebas positivas y adversarias, y ejecución `--db` en base aislada con `overall=PASS` reproducible y hasheada. | Pendiente; no ejecutado. |

---

## 7. Trazabilidad y límites

- Hallazgo `H-A01-ISO-02` (PASS técnico provisional): `validation_campaigns/auto-wave1-a01-h-iso-02-2026-12-17/dictamen.md` y `checks/REQ-A-01-H-ISO-02.json`.
- Verificación local de coherencia y límites: `docs/engineering/verificacion-local-independiente-a01-h-iso-02-2026-12-17.md`.
- Auditoría adversarial `H-A01-ISO-01` pendiente: `docs/engineering/audit-pack-a01-h-iso-01-c7a8813e-1a4248c3-2026-12-17.md`.
- Matriz maestra: `docs/engineering/auditoria-maestra-auto-2026-12-16.md`, fila `A-01`.
- Protocolo de cierre: `docs/engineering/protocolo-revision-aceptacion-auto-2026-12-16.md` §3.2, §4 y §6.

Esta ficha no modifica código, esquema, base de datos, campañas, hashes ni gobernanza. No autoriza activación alguna.

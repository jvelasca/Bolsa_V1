# Campaña de registro — Evidencia `overall=PASS` de A-01 sobre `7f91ce37`

- **Campaña:** `auto-wave1-a01-overall-pass-7f91ce37-2026-12-17`
- **Fecha UTC:** 2026-12-17
- **Sujeto auditado:** commit publicado `7f91ce37061f4d1d2a63792403cf918419e27002` (`7f91ce37`), rama `feat/dia-d-por-valor-simulador`; padre `9189b09fa2134e4b2ad164097c44b6b016588212` (`9189b09f`).
- **Árbol:** worktree detached limpio en `7f91ce37` (`dirty=false`); pruebas, linters y CLI ejecutados desde ese worktree, con salidas y logs fuera del árbol rastreado. Worktree eliminado tras la evidencia.
- **Base PostgreSQL aislada:** `bolsa_v1_audit_a01`; `bolsa_v1` no fue usada por la campaña. Alembic observado en `head` = `081_a01_bindings_backfill`.
- **Estado:** PASS técnico local reproducible sobre `7f91ce37`; **A-01 NO CERRADO**; matriz sin cambios.
- **Gobernanza sin cambios:** matriz maestra `0/65`, Gate 0 PIT histórico `BLOCKED`, PR #132 no aprobada y apuntando a otra rama (`feat/dia-d-por-valor-simulador-funcional`, HEAD `41532bd1`), Ruta B no autorizada, AUTO/PAPER no autorizado, workers `OFF`, dinero real no autorizado.

---

## 1. Alcance y cambio del commit `7f91ce37`

El commit contiene 32 ficheros (`449 insertions(+), 35 deletions(-)`) y se apoya sobre la evidencia anterior (`9189b09f`), sin sustituir su historial. `main` permanece en `04796120dc9148faea3963c9b0f295ce0d3a6d8b` y la PR #132 no se modifica. Versión monorepo: `2.11.249-beta`.

1. **Cobertura evidencia a binding** en `packages/py/application/src/bolsa_application/auto_identity_audit.py`: construye el conjunto de `evidenceId` de los bindings, recorre todas las evidencias del snapshot y emite `identity_evidence_unbound:<label>` cuando falta vínculo; `AUTO-ID-03` pasa a `FAIL`. Mantiene la comprobación cruzada de `instrumentId` entre binding y evidencia.
2. **Productor real** en `packages/py/infrastructure/src/bolsa_infrastructure/database/repositories/research_evidence_repository.py`: `insert_evidence()` inserta la evidencia, ejecuta `flush()`, inserta el binding con el mismo `instrument_id`, `evidence_id` y `created_at`, y ejecuta otro `flush()`, todo en la misma `AsyncSession` y sin commit independiente. `emit_evidence_for_trial()` y `emit_evidence_for_dia_d_session()` usan el repositorio; la ruta de persistencia DÍA-D confirma la sesión después del caso de uso.
3. **Migración `081_a01_bindings_backfill`** en `packages/py/infrastructure/alembic/versions/081_a01_bindings_backfill.py`: `down_revision = 080_auto_evidence_bindings`; obtiene instrumento y fecha de `research_evidence`; `ON CONFLICT (instrument_id, evidence_id) DO NOTHING` evita duplicados; el `downgrade` elimina únicamente las filas con `source='a01_backfill_081'`. El identificador respeta el límite de `alembic_version.version_num`.
4. **Pruebas añadidas/actualizadas**, entre ellas `test_pg_evidences_without_bindings_fails_closed`, `test_pg_research_evidence_repository_inserts_durable_binding`, `test_migration_081_backfills_missing_bindings_idempotently` y las pruebas unitarias de evidencia sin binding, además del bump de versión y del head Alembic en guardas PG.

La auditoría independiente comunicada sobre este commit emite **PASS técnico sobre código y CI** de `7f91ce37`. No equivale al cierre formal de A-01. Quedan señalados como no bloqueantes dos pruebas de endurecimiento no incorporadas en este acto: fallo de inserción del binding con comprobación de no persistencia de la evidencia, y test de `downgrade` que verifique eliminación de bindings del backfill 081 conservando los del productor normal.

---

## 2. Resultados locales verificados sobre `7f91ce37`

Entorno: Windows 10.0.26300, Python 3.12.13, PostgreSQL 16 local (`bolsa-postgres`, puerto 5432), base aislada `bolsa_v1_audit_a01`. Variables: `AUTO_AUDIT_PG_DATABASE_URL=postgresql+psycopg://bolsa:bolsa_dev@localhost:5432/bolsa_v1_audit_a01`, `DATABASE_URL=postgresql://bolsa:bolsa_dev@localhost:5432/bolsa_v1_audit_a01` (pytest), `AUTO_AUDIT_PG_REQUIRED=1`, `PYTHONDONTWRITEBYTECODE=1`.

| Comprobación | Resultado observado | Evidencia |
| --- | --- | --- |
| Snapshot DB A-01 (`test_auto_identity_audit_db_snapshot.py -q -rs`) | `49 passed`, exit 0, 0 skips | `logs/A01_db_snapshot.log` |
| PostgreSQL aislado A-01 (`test_auto_identity_audit_pg.py -q -rs`) | `7 passed`, exit 0, 0 skips | `logs/A01_pg_isolated.log` |
| Aplicación identidad (`packages/py/application/tests/test_auto_identity_audit.py -q -rs`) | `19 passed`, exit 0, 0 skips | `logs/A01_application_identity.log` |
| Suite A-01 completa (5 ficheros: aplicación, snapshot, PG, cadena battery y cadena PnL residual) | `79 passed`, exit 0, 0 skips | `logs/A01_full_suite.log` |
| Contrato de esquema y head Alembic (`test_schema_contract.py`, `test_alembic_global_head_and_revision_id_length.py`) | `8 passed`, exit 0 | `logs/A01_schema_contract.log` |
| Schema drift gate PG (`test_schema_drift_gate_pg.py`) | `3 passed`, exit 0 | `logs/A01_schema_drift_gate.log` |
| Ruff (`ruff check packages/py apps/api-python --config pyproject.toml`) | `All checks passed!`, exit 0 | `logs/ruff.log` |
| Import-linter (`lint-imports --config packages/py/.importlinter`) | `Contracts: 4 kept, 0 broken`, exit 0 | `logs/import_linter.log` |
| Mypy local | `NOT_RUN`: error local de entorno Windows (`DLL load failed while importing mypy`, directiva de Control de aplicaciones); contrastado con el job remoto `quality` en success | `logs/mypy.log` |

Nota de limpieza previa a la siembra: la base aislada contenía 4 filas huérfanas sintéticas de `auto_exit_orders` (`instrument_id` `inst-idch-*` / `inst-idchp-*`) procedentes de una ejecución anterior, y la suite A-01 de 5 ficheros dejó otras 4 en la misma tabla. Se eliminaron solo esas filas sintéticas en `bolsa_v1_audit_a01` antes de la siembra CLI; queda registrado en `logs/A01_db_preclean.log`. No se tocó `bolsa_v1` ni datos no sintéticos.

---

## 3. Evidencia CLI reproducible en base aislada

Se sembraron dos cadenas completas (perfiles `es` y `mx`, ticker `BBVA` en colisión, `instrumentId` canónicos distintos) cubriendo las 14 capas AUTO con 2 filas por capa, token `evid7f91ce37`, en base migrada a `head` (`081_a01_bindings_backfill`). El resumen está en `artifacts/a01_seed_summary.json`: `token=2` y `total=2` en las 15 tablas contadas (instrumentos y 14 capas).

La CLI `auto_identity_audit.py --db` se ejecutó **sin `DATABASE_URL`** en el proceso, usando solo `AUTO_AUDIT_PG_DATABASE_URL`, desde el worktree limpio en `7f91ce37`, con salida fuera del árbol.

| Caso | Exit | Observable | `evidenceHash` | Artefacto |
| --- | ---: | --- | --- | --- |
| Run 1 base aislada | 0 | `overall=PASS`; `AUTO-ID-01/02/03=PASS`; `issues=[]`; `notMeasured=[]`; 14 capas `measured` con 2 filas cada una; `bindings=2`; `code.sha=7f91ce37...`; `dirty=false` | `sha256:edd3b8ea7a3b2e66eabd71dc76798f01c26f56c78aee51656934c999e053af00` | `artifacts/auto_identity_audit.db.json` |
| Run 2 reproducibilidad | 0 | `report` idéntico a run 1 y mismo `evidenceHash`; solo difiere `generatedAtUtc` | `sha256:edd3b8ea7a3b2e66eabd71dc76798f01c26f56c78aee51656934c999e053af00` | `artifacts/auto_identity_audit.db.run2.json` |

Las 14 capas medidas en `AUTO-ID-02` son `ohlcv`, `sectorObservations`, `trials`, `proposals`, `candidates`, `versions`, `journal`, `reservations`, `pendingOrders`, `exits`, `transactions`, `fills`, `evidences` y `bindings`, todas con recuento `2`. La verificación automatizada de artefactos y comparación de pasadas está en `logs/A01_evidence_verification.log` (exit 0).

Al terminar, `cleanup_full_identity_chain` eliminó todas las filas del token y `artifacts/a01_cleanup_summary.json` verifica `token=0` y `total=0` en las 15 tablas contadas.

---

## 4. CI remoto y dictamen

El CI remoto sobre `7f91ce37` figura como observado por la auditoría independiente (consultado en GitHub; no re-ejecutado desde esta campaña local):

- **Python CI** run `50053395520`: `SUCCESS`; `quality` (Ruff, Import-linter, Mypy, Pytest), `a01-audit-pg`, `auto-v2-durable-pg`, `lifecycle-pg`, `grammar-discovery-pg` y `paper-forward-pg` correctos.
- **Frontend CI** run `50053395511`: `SUCCESS`.
- **Fase 2 scientific** run `50053395505`: `SUCCESS`.
- **Optimize lab** run `50053395828`: `SUCCESS`.

Dictamen de esta campaña: **PASS técnico local reproducible de la evidencia `overall=PASS` de A-01 sobre `7f91ce37`**, coherente con el dictamen independiente de código y CI. La campaña no cierra `A-01` ni aplica adjudicación en la matriz maestra.

Límites:

- Evidencia sobre PostgreSQL aislado con datos sintéticos y controlados; acredita la identidad canónica AUTO sobre la cadena sembrada, no el cierre formal de A-01 ni la validez sobre datos históricos reales.
- Mypy local no ejecutado por bloqueo de entorno Windows; cubierto por el job remoto `quality`.
- No se incorporan los dos tests de endurecimiento no bloqueantes señalados por la auditoría.
- No se modifica código, `main`, PR #132, matriz maestra, borradores de cierre ni campañas históricas.

## Decisión de activación

**NO AUTORIZADA.** Gate 0 `BLOCKED`; PR #132 no aprobada; Ruta B no autorizada; AUTO/PAPER no autorizado; workers `OFF`; dinero real no autorizado.

# Campaña de registro — Bindings durables A-01 y evidencia `overall=PASS`

- **Campaña:** `auto-wave1-a01-overall-pass-2026-12-17`
- **Fecha UTC:** 2026-12-17
- **Sujeto auditado:** commit local `a033cc70c6261330256509b37759b5f3157d2f4e` (`a033cc70`), rama `feat/dia-d-por-valor-simulador`; padre `1d0a8892650b3568318aecd4de9f04497a5d7f49` (`1d0a8892`).
- **Árbol:** worktree detached limpio en `a033cc70` (`dirty=false`); la CLI se ejecutó desde ese worktree con salidas y logs fuera del mismo para no contaminar `git status`.
- **Base PostgreSQL aislada:** `bolsa_v1_audit_a01`; `bolsa_v1` no fue usada por la campaña.
- **Estado:** brecha `overall=PASS` de A-01 resuelta técnicamente en local con las 14 capas medidas; **A-01 sin cierre formal**; **NO CERRADO** en matriz.
- **Gobernanza sin cambios:** matriz maestra `0/65`, Gate 0 PIT histórico `BLOCKED`, PR #132 no aprobada, Ruta B no autorizada, AUTO/PAPER no autorizado, workers `OFF`, dinero real no autorizado.

## 1. Alcance y cambios del commit `a033cc70`

El commit contiene 17 ficheros (`757 insertions(+), 45 deletions(-)`) y resuelve la brecha documentada en `docs/engineering/ficha-brecha-overall-pass-a01-2026-12-17.md`, sin modificar la matriz maestra, el borrador de cierre, campañas históricas ni límites de activación.

1. **Migración `080_auto_evidence_bindings`** (`packages/py/infrastructure/alembic/versions/080_auto_evidence_bindings.py`), posterior a `079_opinion_data_quality`:
   - Crea la tabla `auto_evidence_bindings`.
   - Claves: `binding_id` PK; `instrument_id` FK a `instruments.id` con `ON DELETE CASCADE`; `evidence_id` FK a `research_evidence.id` con `ON DELETE CASCADE`; `strategy_definition_id` nullable; `source`; `created_at` con zona horaria.
   - Restricción única `(instrument_id, evidence_id)` e índice sobre `evidence_id`.
2. **Modelo durable** `AutoEvidenceBindingRow` en `packages/py/infrastructure/src/bolsa_infrastructure/database/models/tables.py`, exportado en `models/__init__.py`.
3. **Carga en auditoría** (`apps/api-python/scripts/auto_identity_audit.py::_load_db_snapshot`): lee `auto_evidence_bindings` y declara `bindings` como capa `measured`; una tabla ausente o ilegible sigue fallando cerrado. Las 14 capas AUTO se declaran `measured` y `AUTO-ID-03` valida la coherencia cruzada entre `bindings` y `evidences`.
4. **Pruebas**:
   - `apps/api-python/tests/_a01_full_chain_seed.py`: helper de siembra/limpieza sintética de cadena completa A-01 (14 capas, dos perfiles `es`/`mx` con el mismo ticker `BBVA` y distinto `instrumentId`).
   - `apps/api-python/tests/test_auto_identity_audit_db_snapshot.py`: expectativa de `bindings` medida y fallo cerrado ante tabla ilegible.
   - `apps/api-python/tests/test_auto_identity_audit_pg.py`: prueba PG de cadena completa con 14 capas medidas y `overall=PASS`, más prueba adversaria de binding cruzado con instrumento incorrecto que falla con `AUTO-ID-03=FAIL`.
   - Guardas de head Alembic en pruebas PG actualizadas a `080_auto_evidence_bindings`.
   - `packages/py/application/tests/test_auto_identity_audit.py`, `test_schema_contract.py` y `test_alembic_global_head_and_revision_id_length.py`: cobertura de bindings y contrato de esquema/head.

## 2. Resultados locales verificados sobre `a033cc70`

Entorno de pruebas: `AUTO_AUDIT_PG_DATABASE_URL=postgresql+psycopg://bolsa:bolsa_dev@localhost:5432/bolsa_v1_audit_a01`, `DATABASE_URL=postgresql://bolsa:bolsa_dev@localhost:5432/bolsa_v1_audit_a01` (pytest), `AUTO_AUDIT_PG_REQUIRED=1`, `PYTHONDONTWRITEBYTECODE=1`.

| Comprobación | Comando resumido | Resultado observado | Evidencia |
| --- | --- | --- | --- |
| Snapshot DB A-01 | `uv run --no-sync pytest apps/api-python/tests/test_auto_identity_audit_db_snapshot.py -q -rs -p no:cacheprovider` | **49 passed**, exit 0, 0 skips | `logs/A01_db_snapshot.log` |
| PostgreSQL aislado A-01 | `uv run --no-sync pytest apps/api-python/tests/test_auto_identity_audit_pg.py -q -rs -p no:cacheprovider` | **4 passed**, exit 0, 0 skips | `logs/A01_pg_isolated.log` |
| Suite A-01 completa (5 ficheros) | `pytest` de snapshot + PG + cadena battery + cadena PnL residual + aplicación | **73 passed**, exit 0, 0 skips | `logs/A01_full_suite.log` |
| Contrato de esquema y head Alembic | `pytest packages/py/infrastructure/tests/test_schema_contract.py packages/py/infrastructure/tests/test_alembic_global_head_and_revision_id_length.py` | **8 passed**, exit 0 | `logs/A01_schema_contract.log` |
| Gate de deriva de esquema PG | `pytest apps/api-python/tests/test_schema_drift_gate_pg.py` | **3 passed**, exit 0 | `logs/A01_schema_drift_gate.log` |
| Ruff | `uv run --no-sync ruff check packages/py apps/api-python --config pyproject.toml` | **All checks passed!**, exit 0 | `logs/ruff.log` |
| Import-linter | `uv run --no-sync lint-imports --config packages/py/.importlinter` | **Contracts: 4 kept, 0 broken**, exit 0 | `logs/import_linter.log` |

La base aislada se migró a `head` (`080_auto_evidence_bindings`). Antes de sembrar se verificó `current_database() == bolsa_v1_audit_a01`; el helper de siembra/limpieza se ejecutó fuera del repositorio y usó el token determinista `evid20261217`.

## 3. Evidencia CLI reproducible en base aislada

Se sembraron dos cadenas completas (perfiles `es` y `mx`, ticker `BBVA` en colisión, `instrumentId` canónicos distintos) cubriendo las 14 capas AUTO con 2 filas por capa (`artifacts/a01_seed_summary.json`). La CLI se ejecutó **sin** `DATABASE_URL`, usando solo `AUTO_AUDIT_PG_DATABASE_URL`, desde el worktree limpio en `a033cc70`.

| Caso | Exit | Observable | `evidenceHash` | Artefacto |
| --- | ---: | --- | --- | --- |
| Run 1 base aislada | 0 | `overall=PASS`; `AUTO-ID-01/02/03=PASS`; `notMeasured=[]`; 14 capas `measured` con 2 filas cada una; `bindings=2`; `code.sha=a033cc70...`; `dirty=false` | `sha256:4a1e4704f9df1e3b7cff14d56f3db65df17937910273e4d422187f486b14b594` | `artifacts/auto_identity_audit.db.json` |
| Run 2 reproducibilidad | 0 | `report` idéntico a run 1, mismo `evidenceHash` y mismo `code`; solo difiere `generatedAtUtc` | `sha256:4a1e4704f9df1e3b7cff14d56f3db65df17937910273e4d422187f486b14b594` | `artifacts/auto_identity_audit.db.run2.json` |

Las 14 capas medidas en `AUTO-ID-02` son: `ohlcv`, `sectorObservations`, `trials`, `proposals`, `candidates`, `versions`, `journal`, `reservations`, `pendingOrders`, `exits`, `transactions`, `fills`, `evidences` y `bindings`, todas con recuento `2`. Los logs completos de ambas ejecuciones están en `logs/A01_auto_identity_audit_db_cli.log` y `logs/A01_auto_identity_audit_db_cli_run2.log`.

Al terminar, `cleanup_full_identity_chain` eliminó todas las filas del token; `artifacts/a01_cleanup_summary.json` verifica `total=0` y `token=0` en las 15 tablas contadas (`instruments` y las 14 capas), dejando la base aislada sin residuos de la siembra.

## 4. Dictamen y límites

- **Brecha `overall=PASS`:** resuelta técnicamente en local; la auditoría `--db` ya no emite `identity_layer_unavailable:bindings` y produce `overall=PASS` real con las 14 capas medidas y referencias cruzadas consistentes.
- **A-01:** permanece **NO CERRADO**; no se aplica adjudicación en la matriz maestra y no se modifica la gobernanza.
- **Límites:** evidencia local sobre PostgreSQL aislado con datos sintéticos; no se ejecutó CI remoto para `a033cc70` en esta campaña. El PASS acredita la identidad canónica transversal AUTO sobre la cadena sembrada, no el cierre formal de A-01 ni autorización de activación.
- La documentación no rastreada de la auditoría adversarial previa de Fase 1 (`docs/engineering/auditoria-adversarial-a01-h-iso-01-h-iso-02-2026-12-17.md`) se mantiene intacta y fuera de la matriz.

## Decisión de activación

**NO AUTORIZADA.** Gate 0 `BLOCKED`; PR #132 no aprobada; Ruta B no autorizada; AUTO/PAPER no autorizado; workers `OFF`; dinero real no autorizado.

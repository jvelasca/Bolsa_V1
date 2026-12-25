# Dictamen de campana — Remediacion A-01 y sellado 2.11.248-beta

- **Campana:** `auto-wave1-a01-pg-remediacion-2026-12-17`
- **Fecha UTC:** 2026-12-17
- **Sujeto auditado:** arbol local, rama `feat/dia-d-por-valor-simulador`, HEAD `b163a4c245a014e1010c90bc704f972ffdde67f6` (`b163a4c2`, `fix(auto): remediacion A-01 conexion aislada y sello 2.11.248-beta`)
- **Arbol:** rastreado limpio (`dirty=false`) en la generacion de artefactos; evidencia y dictamen independiente previo incorporados despues en commit de evidencia
- **Base PostgreSQL aislada:** `bolsa_v1_audit_a01`; `bolsa_v1` no usada por la campana
- **Estado de campana:** `BLOCKED` (Gate 0 PIT historico); estado tecnico `PASS_A01_PG_PENDIENTE_DICTAMEN_INDEPENDIENTE`
- **A-01:** PASS tecnico de campana local; **NO CERRADO** hasta dictamen independiente
- **Gobernanza sin cambios:** matriz maestra `0/65`, Gate 0 PIT historico `BLOCKED`, PR #132 no aprobada, Ruta B no autorizada, AUTO/PAPER no autorizado, workers `OFF`, dinero real no autorizado

## 1. Defectos corregidos

| ID | Correccion implementada | Verificacion |
| --- | --- | --- |
| A01-PG-01 | `auto_identity_audit.py` separa la implementacion asincrona reutilizable `async def run_audit(args)` (con `await _load_db_snapshot()`) de `main()` sincrono, que solo crea el event loop en el borde CLI. | Test PG invoca `await script_module.run_audit(script_module._parse_args(["--db"]))` dentro del test async; sin event loops anidados ni warnings. |
| A01-PG-02 | `test_audit_pg_isolation_helper_rejects_application_and_missing_db` aislado con `monkeypatch.delenv/setenv`; deja de suponer un entorno global vacio. | Suite completa PASS con `AUTO_AUDIT_PG_DATABASE_URL` declarada; casos de ausencia/vacio, legacy ignorada, `bolsa_v1`, base no permitida y base permitida. |
| A01-ENV-01 | Nuevo `packages/py/infrastructure/src/bolsa_infrastructure/database/audit_pg.py`: URL exclusiva desde `AUTO_AUDIT_PG_DATABASE_URL` (nunca `DATABASE_URL`, `get_settings()` ni `.env`), allowlist `bolsa_v1_audit*`, rechazo de ausente/`bolsa_v1`/otras bases antes de crear engine, `SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY` y verificacion de `current_database()` y `SHOW transaction_read_only`. `_auto_audit_common` usa esta sesion segura. | Rechazo hermetico de configuraciones invalidas antes de crear engine; test PG verifica destino `bolsa_v1_audit_a01` y `transaction_read_only=on`; test PG con `DATABASE_URL` envenenada con `bolsa_v1` lee la aislada; CLI standalone sin `DATABASE_URL` y con `.env` a `bolsa_v1` lee la aislada. |

## 2. Ejecuciones de regresion

| Ejecucion | Resultado | Evidencia |
| --- | --- | --- |
| Suite PostgreSQL aislada (`test_auto_identity_audit_pg.py -q -rs`) | **PASS: 3 passed, 0 skipped**, exit 0 | `logs/A01_pg_identity.log` |
| Suite A-01 completa (5 ficheros) con `AUTO_AUDIT_PG_REQUIRED=1` | **PASS: 55 passed, 0 skipped**, exit 0 | `logs/A01_unit_identity_pg.log` |
| CLI `--db` standalone sin `DATABASE_URL` (con `.env` a `bolsa_v1`), ejecucion 1 | exit 2; `overall=FAIL` cerrado esperado; `issues=[identity_catalog_empty, identity_layer_unavailable:bindings]`; `evidenceHash=sha256:7c30b049...` | `logs/A01_auto_identity_audit_db_cli.log`, `artifacts/auto_identity_audit.db.json` |
| CLI `--db` standalone, ejecucion 2 (reproducibilidad) | exit 2; `report` y `evidenceHash` identicos a ejecucion 1 | `logs/A01_auto_identity_audit_db_cli_run2.log`, `artifacts/auto_identity_audit.db.run2.json` |
| CLI `--db` con `AUTO_AUDIT_PG_DATABASE_URL=.../bolsa_v1` | exit 2; rechazo `audit_pg_not_isolated_database:bolsa_v1` antes de crear engine | `logs/A01_cli_reject_bolsa_v1.log`, `artifacts/auto_identity_audit.reject_bolsa_v1.json` |
| CLI `--db` sin `AUTO_AUDIT_PG_DATABASE_URL` y con `DATABASE_URL`/`.env` a `bolsa_v1` | exit 2; rechazo `audit_pg_database_url_missing` antes de crear engine | `logs/A01_cli_reject_missing_url.log`, `artifacts/auto_identity_audit.reject_missing_url.json` |

Los cuatro artefactos CLI declaran `report.code.sha=b163a4c245a014e1010c90bc704f972ffdde67f6` y `report.code.dirty=false`; no se repite el hallazgo H-T1 de campanas previas. Las ejecuciones CLI no son un PASS de A-01: en base aislada vacia el resultado fail-closed `overall=FAIL` con `bindings` no medido es el comportamiento esperado.

## 3. Aislamiento de la base operativa `bolsa_v1`

- Las pruebas se ejecutaron con `DATABASE_URL` apuntando a `bolsa_v1_audit_a01` y `AUTO_AUDIT_PG_DATABASE_URL` a la misma base dedicada; `AUTO_AUDIT_PG_REQUIRED=1`.
- El fixture de integracion `audit_identity_pg_factory` migra a `head` la base aislada `bolsa_v1_audit_a01` y siembra/limpia filas sinteticas. La auditoria `auto_identity_audit.py` y su CLI `--db` no ejecutan migraciones ni escrituras: solo `SELECT` en transaccion read-only verificada.
- La CLI standalone se ejecuto **sin** `DATABASE_URL` en el proceso y con el `.env` del repositorio apuntando a `bolsa_v1`; la auditoria leyo la base aislada y la verificacion de destino/read-only paso.
- Se observaron cambios en `pg_stat_database` de `bolsa_v1` durante la ventana de campana. La inspeccion de procesos y `pg_stat_activity` muestra un stack dev preexistente activo desde el 15-16/12 (`run_dev.py` PID 13532/42440 en `:8000`, `scheduler_worker` PID 9012, `queue_poll_worker` PID 8808, `dia_d_sector_pit_dataset_watch.py` PID 36348) con 12 sesiones abiertas sobre `bolsa_v1`. Esos procesos no fueron iniciados ni detenidos por esta campana. Los cambios en `bolsa_v1` no son imputables a la campana: evidencia en `logs/bolsa_v1_pg_stat_before.txt`, `logs/bolsa_v1_pg_stat_after.txt`, `logs/bolsa_v1_pg_stat_activity.txt` y `logs/bolsa_v1_background_processes.txt`.

## 4. Integridad de campanas previas

Se recalcularon los SHA-256 declarados en `hashes.sha256` de las cuatro campanas previas:

| Campana | Hashes verificados | Resultado |
| --- | ---: | --- |
| `auto-wave1-2026-12-16` | 37/37 | OK, sin discrepancias |
| `auto-wave1-remediacion-2026-12-16` | 19/19 | OK, sin discrepancias |
| `auto-wave1-remediacion-f1f3-2026-12-16` | 25/25 | OK, sin discrepancias |
| `auto-wave1-a01-pg-2026-12-17` | 9/9 | OK, sin discrepancias |

Ninguna campana previa fue modificada. La evidencia de esta campana es nueva y esta ligada al commit de codigo `b163a4c2` (sello `2.11.248-beta`).

## 5. Estado de A-01 y gobernanza

- A-01 queda en **PASS tecnico de campana local y NO CERRADO**, pendiente de dictamen independiente sobre la nueva evidencia y sobre el tratamiento de la capa `bindings` no disponible (FAIL explicito).
- A-02, A-07 y A-09 siguen registrados como candidatos con PASS independiente previo sobre `5639383f`, sin cierre aplicado.
- Matriz maestra: `0/65` (ningun cierre aplicado).
- Gate 0 PIT historico: `BLOCKED`.
- PR #132: no aprobada. Ruta A: aprobada; Ruta B: no autorizada.
- AUTO/PAPER: no autorizado; workers: `OFF`; dinero real: no autorizado.

## 6. Siguiente paso

1. Auditoria independiente de A-01 sobre `b163a4c2` y esta campana (`validation_campaigns/auto-wave1-a01-pg-remediacion-2026-12-17/`).
2. Solo tras dictamen independiente favorable, adjudicacion formal conjunta de A-01, A-02, A-07 y A-09 en la matriz maestra.

## Decision de activacion

**NO AUTORIZADA.** Gate 0 `BLOCKED`; PR #132 no aprobada; Ruta B no autorizada; AUTO/PAPER no autorizado; workers `OFF`; dinero real no autorizado.

# Dictamen de campana — Registro de candidatos PASS y PostgreSQL aislado A-01

- **Campana:** `auto-wave1-a01-pg-2026-12-17`
- **Fecha UTC:** 2026-12-16 (2026-12-17 local, UTC+1)
- **Sujeto auditado:** arbol local, rama `feat/dia-d-por-valor-simulador`, HEAD limpio `5639383fe8cea2b54e6354d9b4df5df2c6a9facc` (`5639383f`)
- **Arbol:** rastreado limpio (`dirty=false`); evidencia no rastreada en `validation_campaigns/` y el informe independiente no rastreado en `docs/engineering/`
- **Dictamen independiente de referencia:** `docs/engineering/auditoria-independiente-remediacion-f1f3-ola1-2026-12-16.md` (`sha256:9fe25d93ad299233ff77bd2e54e2fa17ed8d88a5055eaf1d9b3736c56e8c4489`)
- **Base PostgreSQL aislada:** `bolsa_v1_audit_a01` (nueva, propietario `bolsa`, en contenedor local `bolsa-postgres`); `bolsa_v1` no modificada
- **Estado de campana:** `BLOCKED`; estado tecnico `FAIL_A01_PG`
- **Gobernanza sin cambios:** matriz maestra `0/65`, Gate 0 PIT historico `BLOCKED`, PR #132 no aprobada, Ruta B no autorizada, AUTO/PAPER no autorizado, workers `OFF`, dinero real no autorizado

## 1. Candidatos a cierre con PASS independiente (registrados, SIN cierre)

Se registran en `adjudicacion-candidatos.json` conforme a la seccion 4 del protocolo de revision y aceptacion AUTO. Los tres PASS acreditan las rutas verificadas en `5639383f`, no la certificacion global de AUTO.

| Requisito | Dictamen independiente | Cierre formal | Estado del registro |
| --- | --- | --- | --- |
| A-02 (F1) | PASS independiente | NO aplicado | Candidato a cierre registrado (`closureApplied=false`) |
| A-07 (F2) | PASS independiente | NO aplicado | Candidato a cierre registrado (`closureApplied=false`) |
| A-09 (F3) | PASS independiente | NO aplicado | Candidato a cierre registrado (`closureApplied=false`) |
| A-01 | Sin dictamen independiente; suite PG local FAIL | NO aplicado | Pendiente de correccion y nueva ejecucion |

Se conservan expresamente las observaciones del dictamen independiente:
- **H-T1 (trazabilidad):** los artefactos CLI de campanas anteriores contienen `report.code.sha=08925d4b`; la reejecucion independiente sobre `5639383f` es la evidencia autoritativa. La distincion se conserva.
- **F1/F3 (endurecimiento):** H-F1-01 (copia superficial del contrato), H-F1-02 (atajo DTO preconstruido) y H-F1-03 (forma de `policyGate`) son observaciones no bloqueantes, no alcanzables por las rutas reales verificadas.
- **F2 (excepcion):** el unico `allow_legacy_calendar=True` no-test esta en el arnes de auditoria de causalidad; no es una via legacy abierta en produccion.

## 2. A-01 — Ejecucion PostgreSQL aislada: FAIL (no PASS)

La base dedicada `bolsa_v1_audit_a01` fue creada y declarada explicitamente con `AUTO_AUDIT_PG_DATABASE_URL`, `AUTO_AUDIT_PG_REQUIRED=1` y `DATABASE_URL` apuntando a la misma base aislada. La suite se ejecuto realmente y fallo:

| Ejecucion | Resultado | Log |
| --- | --- | --- |
| Suite PG aislada (`test_auto_identity_audit_pg.py -q -rs`) | **1 failed, 1 passed** (`test_pg_same_ticker_canonical_orphan_and_casing_audit` PASS; `test_pg_db_audit_maps_trial_hypothesis_real_fills_and_readonly_cli` FAIL) | `logs/A01_pg_identity.log` |
| Suite A-01 completa (hermetica + PG) | **2 failed, 48 passed** | `logs/A01_unit_identity_pg.log` |
| CLI `--db` standalone (solo lectura) | exit 2; `overall=FAIL`; `issues=[identity_catalog_empty, identity_layer_unavailable:bindings]`; comportamiento fail-closed esperado | `logs/A01_auto_identity_audit_db_cli.log`, `artifacts/auto_identity_audit.db.json` |

Fallos observados:
1. **A01-PG-01:** el test async invoca sincronicamente `script_module.main(["--db"])`; `run_async` abre un nuevo event loop dentro del loop de pytest-asyncio y la CLI falla con `identity_source_unavailable:RuntimeError:Cannot run the event loop while another loop is running`.
2. **A01-PG-02:** `test_audit_pg_isolation_helper_rejects_application_and_missing_db` asume que `AUTO_AUDIT_PG_DATABASE_URL`/`AUDIT_PG_DATABASE_URL` no estan definidas al inicio; al declararlas para ejecutar la suite PG, la suite A-01 completa falla en esa asercion.
3. **A01-ENV-01 (aislamiento):** `_load_db_snapshot` usa `get_settings()`/`DATABASE_URL` (con `load_dotenv override=False`). Sin declarar tambien `DATABASE_URL` aislada, la primera invocacion leyo `.env` (`bolsa_v1`) en transaccion READ ONLY y la suite fallo con `identity_catalog_empty` y `trials` vacios. No hubo escrituras en `bolsa_v1`. Se corrigio el entorno declarando `DATABASE_URL` aislada.

No se modifica codigo ni pruebas para forzar PASS; A-01 permanece **NO CERRADO** y requiere correccion de los defectos de arnes/prueba, nueva ejecucion PostgreSQL aislada en PASS y dictamen independiente.

## 3. Siguiente paso

1. Corregir el arnes/pruebas de A-01 (A01-PG-01, A01-PG-02 y aislamiento de `DATABASE_URL`) y re-ejecutar la suite PostgreSQL aislada hasta PASS.
2. Obtener dictamen independiente de A-01 sobre la nueva evidencia.
3. Solo entonces realizar la adjudicacion formal conjunta de A-02, A-07, A-09 y A-01 en la matriz maestra.

## Decision de activacion

**NO AUTORIZADA.** Gate 0 `BLOCKED`; PR #132 no aprobada; Ruta B no autorizada; AUTO/PAPER no autorizado; workers `OFF`; dinero real no autorizado.

# Dictamen de campaña — Preparación auditoría independiente F1–F3 (A-02, A-07, A-09) y A-01

- **Campaña:** `auto-wave1-remediacion-f1f3-2026-12-16`
- **Fecha UTC:** 2026-12-16
- **Sujeto auditado:** árbol local, rama `feat/dia-d-por-valor-simulador`, HEAD limpio `5639383fe8cea2b54e6354d9b4df5df2c6a9facc` (`5639383f`)
- **Árbol:** limpio (`dirty=false`); todos los cambios de remediación Ola 1 y F1–F3 están confirmados en el HEAD. `validation_campaigns/` es evidencia no rastreada excluida del árbol auditado, igual que en las campañas previas.
- **Atribución:** solo árbol local; no se atribuye a `main` `04796120dc9148faea3963c9b0f295ce0d3a6d8b` ni a PR #132 `41532bd1d48a99bd4ac3d5a82ebadc8826f12094`
- **Campañas históricas:** `auto-wave1-2026-12-16` (37/37 hashes OK) y `auto-wave1-remediacion-2026-12-16` (19/19 hashes OK) no modificadas
- **Estado de campaña:** `BLOCKED`; estado técnico `INCONCLUSIVE`
- **Fixtures:** `SYNTHETIC_TECHNICAL`, `isHistorical=false`, `validatesPitHistory=false`, `validatesEconomicResults=false`

## Resumen ejecutivo

La campaña aporta evidencia técnica reproducible para la nueva auditoría independiente F1–F3 sobre un HEAD limpio.

- **A-02 (F1):** **PASS técnico**. Contrato de calidad obligatorio y validado en `RiskDecision`, `check_opening`, `opening_permission` y todas las rutas de `execution_router` (`riskEngine`, `gate_evaluated`, sesiones `accepted`/`vetoed`/`idempotent_skip`, dry-run y `_persist_risk_session`). 72 pruebas adversariales PASS; 264 de la suite previa A-02/A-09 PASS.
- **A-07 (F2):** **PASS técnico**. `run_mode_a` y `run_mode_b` usan `allow_legacy_calendar=False` por defecto y fallan cerrados sin manifiesto; el camino legacy exige opt-in explícito. 198 pruebas PASS (superset de las 154 previas).
- **A-09 (F3):** **PASS técnico**. Migración `079_opinion_data_quality`, persistencia y mapeo de `data_quality`, contrato medido fail-closed en `DailyOpinionService`, DTO no nulo, OpenAPI/`schema.d.ts` regenerados y propagación `opinion.dataQuality` al cockpit/`DecisionExplainPanel`. 47 Python F3, 87 web dirigidos, 3096 web completos, 1041 shared (+1 todo), typecheck y `contract:check` PASS.
- **A-01:** **INCONCLUSIVE / NO CERRADO**. Pruebas herméticas PASS (48 passed, 2 skipped), pero la suite PostgreSQL aislada queda **NOT_RUN** (2 skipped) porque `AUTO_AUDIT_PG_DATABASE_URL`/`AUDIT_PG_DATABASE_URL` no se declaró. No se convierte `NOT_RUN` en `PASS` y no se reutiliza `bolsa_v1`.

**Sin cierre aplicado:** A-02, A-07 y A-09 son candidatos técnicos pendientes de la nueva auditoría independiente. La matriz maestra permanece **0/65**. Gate 0 PIT histórico `BLOCKED`; PR #132 no aprobada; Route B no autorizada; AUTO/PAPER no autorizado; workers `OFF`; dinero real no autorizado.

## Resultados por requisito

| Requisito | Comprobación | PASS técnico | Veredicto propuesto | Veredicto final | Evidencia principal |
| --- | --- | --- | --- | --- | --- |
| A-01 | INCONCLUSIVE (PG aislado NOT_RUN) | Hermético sí; PG `NOT_RUN` | NO CERRADO | Pendiente PG aislado + verificador independiente | `checks/REQ-A-01.json`, `logs/A01_unit_identity.log`, `logs/A01_pg_identity_NOT_RUN.log` |
| A-02 | PASS (F1) | Sí | CERRADO | Pendiente verificador independiente; sin cierre aplicado | `checks/REQ-A-02.json`, `logs/F1_router_adversarial.log`, `artifacts/auto_data_integrity_audit.fixture.json` |
| A-07 | PASS (F2) | Sí | CERRADO | Pendiente verificador independiente; sin cierre aplicado | `checks/REQ-A-07.json`, `logs/A07_F2_calendar.log` |
| A-09 | PASS (F3) | Sí | CERRADO | Pendiente verificador independiente; sin cierre aplicado | `checks/REQ-A-09.json`, `logs/F3_opinion_contract.log`, `logs/F3_web_targeted.log` |

## Evidencia reproducible (exit 0)

| Bloque | Comando resumido | Resultado | Log |
| --- | --- | --- | --- |
| A-01 hermético | `uv run pytest` identidad unitaria, snapshot `--db`, repositorio, CLI y PG (skip) | 48 passed, 2 skipped | `logs/A01_unit_identity.log` |
| A-01 PG aislado | `uv run pytest apps/api-python/tests/test_auto_identity_audit_pg.py -q -rs` | **NOT_RUN** (2 skipped) | `logs/A01_pg_identity_NOT_RUN.log` |
| A-01 CLI | `auto_identity_audit.py --out artifacts/auto_identity_audit.fixture.json` (x2) | overall=PASS, checks=3, issues=[]; report/evidenceHash idempotentes | `logs/A01_auto_identity_audit.log`, `logs/A01_auto_identity_audit.idempotency.log` |
| A-02/A-09 previo | `uv run pytest` contrato, vectores, opening, monitor, DTO API, journal, lab_pool, caos | 264 passed | `logs/A02_A09_data_quality.log` |
| F1 router | `uv run pytest` `test_f1_risk_and_router_data_quality`, `test_execution_router*`, `test_risk_engine*`, `test_opening_permission` | 72 passed | `logs/F1_router_adversarial.log` |
| F3 opinión | `uv run pytest` servicio/stance/telemetría, repositorio, alembic, DTO API, query GET/POST | 47 passed | `logs/F3_opinion_contract.log` |
| A-02/A-07 CLI | `auto_data_integrity_audit.py --out artifacts/auto_data_integrity_audit.fixture.json` (x2) | overall=PASS, checks=17, issues=[]; report/evidenceHash idempotentes | `logs/A02_auto_data_integrity_audit.log`, `logs/A02_auto_data_integrity_audit.idempotency.log` |
| A-07/F2 | `uv run pytest` calendario, manifiestos, DÍA-D walk/runs/audit/mode_b/lab_score/walk_metrics, status, contexto, value_run, gate0 | 198 passed | `logs/A07_F2_calendar.log` |
| F3 web dirigido | `pnpm --filter @bolsa/web exec vitest run` 6 ficheros con `--maxWorkers=6` | 87 passed (6 ficheros) | `logs/F3_web_targeted.log` |
| A-09 web completo | `pnpm --filter @bolsa/web test -- --run --maxWorkers=6` | 3096 passed (414 ficheros) | `logs/A09_web_full_vitest.log` |
| A-09 shared | `pnpm --filter @bolsa/shared test -- --run --maxWorkers=6` | 1041 passed \| 1 todo (108 ficheros) | `logs/A09_shared_vitest.log` |
| Typecheck | `pnpm --filter @bolsa/shared typecheck` y `pnpm --filter @bolsa/web typecheck` | exit 0 | `logs/A09_shared_typecheck.log`, `logs/A09_web_typecheck.log` |
| Contrato | `pnpm --filter @bolsa/web contract:check` | OK (OpenAPI + `schema.d.ts` coinciden) | `logs/F3_contract_check.log` |

## Cambios verificados

- **F1 / A-02:** `RiskDecision` exige `data_quality` no nulo y validado; `to_dict()` nunca emite `dataQuality: null`; `check_opening` adjunta contrato validado o ausencia fail-closed en todos los retornos; `opening_permission` construye el contrato antes del gate; `execution_router` cierra `riskEngine`, `gate_evaluated`, veto, `idempotent_skip`, `accepted` fill, dry-run y validación previa de `_persist_risk_session`.
- **F2 / A-07:** `allow_legacy_calendar: bool = False` en `run_mode_a` y `run_mode_b`; sin manifiesto lanza `CalendarError("calendar_manifest_required")`; los tests herméticos que necesitan el legacy lo piden explícitamente con `allow_legacy_calendar=True`.
- **F3 / A-09:** migración `079_opinion_data_quality` (`data_quality` JSONB nullable, `down_revision=078_sector_obs_provenance`); modelo y repositorio (`upsert` incluido conflicto); servicio construye contrato medido desde barra EOD/TOP/scores/posición y captura fail-closed a ausencia explícita; DTO `InstrumentDailyOpinionDto` valida/recomputa y nunca devuelve `null`; validador/DTO de calidad extraído a `schemas/data_quality.py`; cockpit y panel verificados con opinión DTO válida, ausente y manipulada.

## Límites y asuntos no medidos

- Toda la evidencia es técnica y sintética; no valida historia PIT real ni resultados económicos.
- PostgreSQL aislado de A-01 queda `NOT_RUN` (2 skipped) al no haber declarado `AUTO_AUDIT_PG_DATABASE_URL`/`AUDIT_PG_DATABASE_URL`; debe ejecutarse antes de proponer cierre de A-01.
- La evidencia se ejecutó antes de confirmar el commit (lint-staged aplicó formato); el árbol confirmado es limpio y el diff de formato no cambia semántica. El baseline queda vinculado al HEAD final `5639383f`.
- Gate 0 PIT histórico sigue `BLOCKED`; cobertura histórica real queda `NOT_RUN`/`INCONCLUSIVE`.
- El cierre propuesto de A-02, A-07 y A-09 requiere la nueva auditoría independiente y no altera la matriz maestra.

## Decisión de activación

**NO AUTORIZADA.** Gate 0 `BLOCKED`; Route A aprobada; Route B no autorizada; PR #132 no aprobada; AUTO/PAPER no autorizado; workers `OFF`; dinero real no autorizado.

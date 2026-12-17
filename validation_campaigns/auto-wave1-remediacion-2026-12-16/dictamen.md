# Dictamen de campaña — Remediación Ola 1 AUTO (A-01, A-02, A-07, A-09)

- **Campaña:** `auto-wave1-remediacion-2026-12-16`
- **Fecha UTC:** 2026-12-16
- **Sujeto auditado:** árbol local, rama `feat/dia-d-por-valor-simulador`, HEAD `08925d4b561902fa7e52eb30a9aeecf5143eebf2`
- **Árbol:** sucio con 64 ficheros rastreados modificados y 16 no rastreados declarados; `dirtyDiffHash = sha256:d014337b633d7f8875baed142249abd03440c086d538de18d7c17affdb6739a0`
- **Atribución:** solo árbol local; no se atribuye a `main` `04796120dc9148faea3963c9b0f295ce0d3a6d8b` ni a PR #132 `41532bd1d48a99bd4ac3d5a82ebadc8826f12094`
- **Campaña histórica:** `validation_campaigns/auto-wave1-2026-12-16` no modificada; sus 37 hashes verifican `OK`
- **Estado de campaña:** `BLOCKED`; estado técnico `INCONCLUSIVE`
- **Fixtures:** `SYNTHETIC_TECHNICAL`, `isHistorical=false`, `validatesPitHistory=false`, `validatesEconomicResults=false`

## Resumen ejecutivo

La remediación conjunta corrige los hallazgos independientes de `A-01`, `A-02`, `A-07` y `A-09` y aporta evidencia técnica reproducible en una campaña nueva.

- **A-02, A-07 y A-09:** evidencia hermética en **PASS**; se proponen como **candidatos a `CERRADO`** pendientes de verificador independiente.
- **A-01:** implementación y pruebas herméticas en **PASS** (48 passed), pero la suite **PostgreSQL aislado queda `NOT_RUN`** (2 skipped) porque `AUTO_AUDIT_PG_DATABASE_URL`/`AUDIT_PG_DATABASE_URL` no se declaró en esta ejecución. No se convierte `NOT_RUN` en `PASS` y no se reutiliza la base de aplicación `bolsa_v1`. Permanece **NO CERRADO** hasta ejecutar PG aislado y verificación independiente.

No se modifica la matriz maestra: **0/65 requisitos cerrados aplicados**. Persisten Gate 0 PIT histórico `BLOCKED`, PR #132 no aprobada, AUTO/PAPER no autorizado, workers `OFF` y dinero real no autorizado.

## Resultados por requisito

| Requisito | Comprobación | PASS técnico | Veredicto propuesto | Veredicto final | Evidencia principal |
| --- | --- | --- | --- | --- | --- |
| A-01 | INCONCLUSIVE (PG aislado NOT_RUN) | Hermético sí; PG `NOT_RUN` | NO CERRADO | Pendiente PG aislado + verificador independiente | `checks/REQ-A-01.json`, `logs/A01_unit_identity.log`, `logs/A01_pg_identity_NOT_RUN.log` |
| A-02 | PASS | Sí | CERRADO | Pendiente verificador independiente | `checks/REQ-A-02.json`, `artifacts/auto_data_integrity_audit.fixture.json` |
| A-07 | PASS | Sí | CERRADO | Pendiente verificador independiente | `checks/REQ-A-07.json`, `logs/A07_calendar.log` |
| A-09 | PASS | Sí | CERRADO | Pendiente verificador independiente | `checks/REQ-A-09.json`, `logs/A09_web_vitest.log`, `logs/A09_web_full_vitest.log` |

## Evidencia reproducible (exit 0)

| Bloque | Comando resumido | Resultado | Log |
| --- | --- | --- | --- |
| A-01 hermético | `uv run pytest` identidad unitaria, snapshot `--db`, repositorio, CLI y PG (skip) | 48 passed, 2 skipped | `logs/A01_unit_identity.log` |
| A-01 PG aislado | `uv run pytest apps/api-python/tests/test_auto_identity_audit_pg.py -q -rs` | **NOT_RUN** (2 skipped) | `logs/A01_pg_identity_NOT_RUN.log` |
| A-01 CLI | `auto_identity_audit.py --out artifacts/auto_identity_audit.fixture.json` | overall=PASS, checks=3, issues=[] | `logs/A01_auto_identity_audit.log` |
| A-02/A-09 Python | `uv run pytest` contrato, vectores, opening, monitor, DTO API, journal | 264 passed | `logs/A02_A09_data_quality.log` |
| A-02/A-07 CLI | `auto_data_integrity_audit.py --out artifacts/auto_data_integrity_audit.fixture.json` | overall=PASS, checks=17, issues=[] | `logs/A02_auto_data_integrity_audit.log` |
| A-07 | `uv run pytest` calendario, manifiestos, DÍA-D walk/runs/audit, scripts Gate 0 | 154 passed | `logs/A07_calendar.log` |
| A-09 web dirigido | `pnpm --filter @bolsa/web exec vitest run` 5 ficheros (contrato, pipeline, paneles, simulador) | 51 passed | `logs/A09_web_vitest.log` |
| A-09 web completo | `pnpm --filter @bolsa/web test -- --run` | 3090 passed (414 ficheros) | `logs/A09_web_full_vitest.log` |
| A-09 shared | `pnpm --filter @bolsa/shared test -- --run` | 1041 passed \| 1 todo (108 ficheros) | `logs/A09_shared_vitest.log` |
| A-09 typecheck | `pnpm --filter @bolsa/web typecheck` | exit 0 | `logs/A09_web_typecheck.log` |

## Cambios verificados

- **A-01:** `ResearchTrialRow.hypothesis_id` se expone como `hypothesisId` (sin falso `proposalId`); `fills` se cargan desde `SimFillFinanceContextRow`; `bindings` sin fuente durable se declaran `unavailable` y producen issue explícito; capas ausentes fallan; el arnés PostgreSQL exige URL explícita y rechaza `bolsa_v1`.
- **A-02:** `opening_decision` adjunta contrato en todas las rutas; se elimina `except Exception: pass`; `validate_data_quality_contract` recomputa severidad, bloqueo, contadores, resumen, política y hash; el snapshot separa valor real de frescura; journal/monitor/DTO fallan cerrado con contrato de ausencia explícito.
- **A-07:** calendario con manifiestos versionados, verificación de digest y catálogo de configuración; propagación a repositorio, contexto operacional, scans, dependencias y DÍA-D; sin manifiesto/venue/fecha fuera de cobertura falla cerrado; sesión válida sin barra falla con `calendar_session_bar_missing`; replay cambia `inputHash` con manifiesto.
- **A-09:** `dataQuality` tipado en DTO/OpenAPI/shared/UI; validador TS recomputa derivados y SHA-256 canónico con paridad Python por vectores compartidos; `AutoNoTradePanel` y `DecisionExplainPanel` muestran `0` real, ausencias con salida propia, ausencia fail-closed si falta contrato y rechazo de contratos manipulados. `OpenAPI`/`schema.d.ts` regenerados con `sync-contract.mjs`.

## Hallazgo corregido durante la ejecución

Al ampliar la ejecución de A-07 y ejecutar `test_dia_d_sim_audit.py`, tres pruebas de causalidad de pack hermético fallaron porque `execute_sim_walk_pack` ahora falla cerrado sin manifiesto de calendario. Se corrigió el arnés `dia_d_sim_causality_audit.py` para usar `allow_legacy_calendar=True` de forma explícita solo en el arnés de auditoría de pack hermético; el motor de producción mantiene `allow_legacy_calendar=False` por defecto. La suite A-07 se re-ejecutó: 154 passed.

## Límites y asuntos no medidos

- Toda la evidencia es técnica y sintética; no valida historia PIT real ni resultados económicos.
- PostgreSQL aislado de A-01 queda `NOT_RUN` (2 skipped) al no haber declarado `AUTO_AUDIT_PG_DATABASE_URL`/`AUDIT_PG_DATABASE_URL`; debe ejecutarse antes de proponer cierre de A-01.
- Gate 0 PIT histórico sigue `BLOCKED`; cobertura histórica real queda `NOT_RUN`/`INCONCLUSIVE`.
- El cierre propuesto de A-02, A-07 y A-09 requiere verificador independiente y no altera la matriz maestra.

## Decisión de activación

**NO AUTORIZADA.** Gate 0 `BLOCKED`; Route A aprobada; Route B no autorizada; PR #132 no aprobada; AUTO/PAPER no autorizado; workers `OFF`; dinero real no autorizado.

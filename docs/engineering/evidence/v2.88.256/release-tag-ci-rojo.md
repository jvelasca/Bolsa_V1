# Release tag CI — ROJO, tag inmóvil — `v2.88.256-beta`

**Fecha de observación:** logs del run de 2026-12-28 UTC.
**Tag auditado:** `v2.88.256-beta`, tag anotado (objeto
`efcff6a6f752424d697285f1c5e8b95f10d1e106`) → commit
`3de8e7c71f75248fe56b753985502a3b52e41616` (pin PAPER tras el sello
`c58c09a95824840aa562b86eac84f51364cfdfd5` = package `2.11.256-beta`,
auditoría externa posterior a `v2.88.255-beta`).
**Rama:** `feat/adr-059-2-demo-empirica`.
**`main`:** `04796120dc9148faea3963c9b0f295ce0d3a6d8b` / `v2.88.247-beta`, sin
cambios. No se fusionan PR abiertas.

**El tag no se mueve.** Este documento se añade en un commit posterior de la
rama (solo docs); **no** forma parte del árbol congelado por el tag y no
invalida el manifiesto [`02-cierre-hashes.sha256.txt`](./02-cierre-hashes.sha256.txt),
que sigue cuadrando contra el árbol del tag. La pre-release pública
[`v2.88.256-beta`](https://github.com/jvelasca/Bolsa_V1/releases/tag/v2.88.256-beta)
permanece publicada sobre el tag inmóvil.

## Resultado

- **Release tag CI:** [run 52294779621](https://github.com/jvelasca/Bolsa_V1/actions/runs/52294779621)
  — **`failure`**. `headBranch` = `v2.88.256-beta`, `headSha` =
  `3de8e7c71f75248fe56b753985502a3b52e41616` (el commit exacto del tag).
  Creado `2026-12-28T12:27:02Z`; actualizado `2026-12-28T12:47:21Z`.

| Job | Resultado |
| --- | --- |
| `frontend (typecheck/lint/test/build + contract:check)` | `success` |
| `playwright (mock E2E)` | `success` |
| `python (ruff/imports/mypy/pytest offline)` | `failure` |
| `playwright (live AUTO daily chain)` | `success` |
| `decision-spine` | `success` |
| `shared (build/typecheck/test)` | `success` |
| `playwright (integrated AUTO S5)` | `success` |
| `a7-gate (A7 C3 chaos live_a7 · dedicated real-PG)` | `success` |
| `lifecycle-pg (Alembic + auth + golden restart)` | `failure` |
| `security (gitleaks)` | `success` |
| `dr-verify (battery DB_DR / TCP CI)` | `success` |
| `replay-repro (regenera el artefacto del sello desde el fixture)` | `success` |
| `playwright (integrated axe)` | `success` |
| `playwright (integrated E2E, opt-in)` | `skipped` |
| `certify (aggregate + artifact)` | `failure` |

Resumen: **11 `success`, 3 `failure`, 1 `skipped`**. El agregado
`certify (aggregate + artifact)` falla por `python` y `lifecycle-pg`; el
artifact de certificación no se genera.

## Jobs en rojo

### 1. `python (ruff/imports/mypy/pytest offline)`

- `Ruff` (`uv run ruff check packages/py apps/api-python --config pyproject.toml`):
  **All checks passed!**
- `Import-linter`: **4 contratos KEPT / 0 broken**.
- `Mypy`: **failure**. `Found 1 error in 1 file (checked 682 source files)`:

```text
packages/py/application/src/bolsa_application/technical_analysis_service.py:937:
error: Item "None" of "AnalysisEngineProfileVersionRow | None" has no attribute "id"  [union-attr]
```

- `Pytest offline`: no llega a ejecutarse porque el paso de Mypy cierra el job
  con código 1.
- Nota de entorno: en esta máquina Windows Mypy local no es ejecutable por
  Application Control; el Release tag CI lo ejecuta sobre Linux y es la
  referencia que detecta este error.

### 2. `lifecycle-pg (Alembic + auth + golden restart)`

Resumen: **10 failed, 237 passed in 71.87s**.

Los 10 fallos son guardias de test que esperan la head antigua
`086_analysis_profile_versions`, mientras la head real del árbol sellado es
`088_profile_rollbacks`. Las migraciones `087_learning_experiments` →
`088_profile_rollbacks` se aplican correctamente en el log; falla la expectativa
de los tests sobre `_ALEMBIC_HEAD`.

Fallos:

- `apps/api-python/tests/test_discovery_evidence_snapshot_pg.py::test_migration_037_roundtrip`
  — `assert '088_profile_rollbacks' == '086_analysis_profile_versions'`.
- `apps/api-python/tests/test_discovery_evidence_snapshot_pg.py::test_migration_036_roundtrip`
  — `assert '088_profile_rollbacks' == '086_analysis_profile_versions'`.
- `apps/api-python/tests/test_discovery_evidence_snapshot_pg.py::test_migration_038_roundtrip`
  — `assert '088_profile_rollbacks' == '086_analysis_profile_versions'`.
- `apps/api-python/tests/test_discovery_evidence_snapshot_pg.py::test_migration_039_roundtrip`
  — `assert '088_profile_rollbacks' == '086_analysis_profile_versions'`.
- `apps/api-python/tests/test_discovery_evidence_snapshot_pg.py::test_migration_040_roundtrip`
  — `assert '088_profile_rollbacks' == '086_analysis_profile_versions'`.
- `apps/api-python/tests/test_auto_v57_auto16_applied_cost_pg.py::test_migration_046_roundtrip_creates_and_drops_the_reference`
  — `AssertionError: la guardia de la head tiene que apuntar a 086_analysis_profile_versions`.
- `apps/api-python/tests/test_dia_d_cycle_verification_pg.py::test_migration_054_roundtrip`
  — `assert '088_profile_rollbacks' == '086_analysis_profile_versions'`.
- `apps/api-python/tests/test_dia_d_cycle_verification_pg.py::test_migration_055_identity_nullable_roundtrip`
  — `assert '088_profile_rollbacks' == '086_analysis_profile_versions'`.
- `apps/api-python/tests/test_auto_v88_27_durable_facts_idempotent_pg.py::test_migration_048_roundtrip_creates_and_drops_the_dedupe_key`
  — `assert '088_profile_rollbacks' == '086_analysis_profile_versions'`.
- `apps/api-python/tests/test_signal_alerts_v111_pg.py::test_migration_054_is_at_head_and_creates_the_outbox`
  — `assert '088_profile_rollbacks' == '086_analysis_profile_versions'`.

### 3. `certify (aggregate + artifact)`

- `Fail if any required job failed`: **failure** por `python` y
  `lifecycle-pg`.
- `Write summary artifact` y `upload-artifact`: skipped por el fallo anterior.

## Consecuencia

- El tag anotado `v2.88.256-beta` permanece en
  `3de8e7c71f75248fe56b753985502a3b52e41616`; **no se reescribe ni se mueve**.
- El sello `.256` **no se declara certificado** por el Release tag CI.
- `v2.88.255-beta` sigue siendo el último tag con Release tag CI en verde
  ([certificación](../v2.88.255/certificacion-ci-verde.md)).
- Cualquier corrección (Mypy en `technical_analysis_service.py` y actualización
  de las guardias de head Alembic en tests PG) debe publicarse como sello
  posterior con nuevo tag, sin alterar este tag ni su manifiesto.

## Límites

- La observación no cambia la decisión científica de ADR-059.2: prerregistro
  **NO AUTORIZADO**, **0 hipótesis selladas o autorizadas**, hold-out
  **CERRADO**, `improvementDemonstrated=false`, `activationAllowed=false`.
- No autoriza despliegue, activación operativa ni promoción AUTO/PAPER/LIVE.
- No sustituye una auditoría independiente de logs, blobs, manifiesto o
  workflow.

## Invariantes

- **DINERO VIRTUAL.** `activationAllowed=false`. AUTO/PAPER **OFF**.
- Worker DÍA-D **OFF** por defecto de producto.
- Sin órdenes reales. Sin promoción de estrategias.
- `main` = `04796120` / `v2.88.247-beta`, sin cambios.
- Tags históricos inmóviles.

## Refs

- [Run 52294779621](https://github.com/jvelasca/Bolsa_V1/actions/runs/52294779621)
- [Job Python 161726823215](https://github.com/jvelasca/Bolsa_V1/actions/runs/52294779621/job/161726823215)
- [Job lifecycle-pg 161726823152](https://github.com/jvelasca/Bolsa_V1/actions/runs/52294779621/job/161726823152)
- [Job certify 161737743761](https://github.com/jvelasca/Bolsa_V1/actions/runs/52294779621/job/161737743761)
- [Entrega auditoría](../../entrega-auditoria-externa-v2.88.256-beta-2026-12-28.md)
- [Notas de release](../../release-notes-v2.88.256-beta.md)
- [Evidence pack](./README.md)
- [Validación local del sello](./validacion-sello.md)
- [Manifiesto SHA-256](./02-cierre-hashes.sha256.txt)
- [Certificación CI verde de `.255`](../v2.88.255/certificacion-ci-verde.md)

# Release tag CI — VERDE, tag inmóvil — `v2.88.257-beta`

**Fecha de observación:** 2026-12-28.
**Tag auditado:** `v2.88.257-beta`, tag anotado (objeto
`0db88bd275210e9c945bfb1eb2206e4923c499d4`) → commit
`12a54099581badc7326534c8bf857b589487baca` (pin PAPER tras el sello
`bd70940b` = package `2.11.257-beta`).
**Rama:** `feat/adr-059-2-demo-empirica`.
**`main`:** `04796120dc9148faea3963c9b0f295ce0d3a6d8b` / `v2.88.247-beta`, sin
cambios.

**El tag no se mueve.** Este documento se añade en un commit posterior de la
rama (solo docs); **no** forma parte del árbol congelado por el tag y no
invalida su manifiesto.

## Resultado

- **Release tag CI:** [run 52303223136](https://github.com/jvelasca/Bolsa_V1/actions/runs/52303223136)
  — **`success`** (attempt 2). `headBranch` = `v2.88.257-beta`, `headSha` =
  `12a54099581badc7326534c8bf857b589487baca` (el commit exacto del tag).
- El attempt 1 fue cancelado tras 15 min con el job `playwright (mock E2E)` aún
  en ejecución; el reintento del mismo job en el mismo run y sobre el mismo SHA
  (attempt 2) terminó en verde, seguido de `certify` en `success`. El tag no se
  movió ni se reescribió.
- Artifact `release-tag-ci-summary` (ID `18055292244`), creado
  `2026-12-28T13:50:52Z`:
  `{"workflow":"release-tag-ci","tag":"v2.88.257-beta","sha":"12a54099581badc7326534c8bf857b589487baca","ref":"refs/tags/v2.88.257-beta","status":"GREEN"}`.

| Job | Resultado | Job ID |
| --- | --- | --- |
| `security (gitleaks)` | `success` | 161764160175 |
| `shared (build/typecheck/test)` | `success` | 161764228479 |
| `decision-spine` | `success` | 161764245421 |
| `frontend (typecheck/lint/test/build + contract:check)` | `success` | 161764159810 |
| `python (ruff/imports/mypy/pytest offline)` | `success` | 161764248567 |
| `playwright (mock E2E)` | `success` | 161764156985 |
| `playwright (integrated AUTO S5)` | `success` | 161764158912 |
| `playwright (integrated axe)` | `success` | 161764253759 |
| `lifecycle-pg (Alembic + auth + golden restart)` | `success` | 161764208615 |
| `replay-repro (regenera el artefacto del sello desde el fixture)` | `success` | 161764239935 |
| `dr-verify (battery DB_DR / TCP CI)` | `success` | 161764242475 |
| `a7-gate (A7 C3 chaos live_a7 · dedicated real-PG)` | `success` | 161764240129 |
| `playwright (integrated E2E, opt-in)` | `skipped` | 161764237819 |
| `certify (aggregate + artifact)` | `success` | 161773526660 |

`lifecycle-pg` dejó en verde los bloques antes omitidos, incluidos Golden Day
2.0, AUTO ruta REAL, universo/DÍA-D, Concurrent AUTO, HardKill recovery, crash
injection matrix y multiproceso AUTO, sin guardas `SKIPPED`.

## Hallazgo de manifiesto (corregido en `.258`)

La verificación de `02-cierre-hashes.sha256.txt` contra un checkout del árbol
del tag detecta **1 discrepancia**:
`apps/api-python/scripts/v2_103_reenvio_settlements_politica.py` (hash del
manifiesto calculado sobre la copia local con CRLF; el blob versionado usa LF
por `.gitattributes`). El resto de líneas cuadra.

Por la regla de inmutabilidad, `v2.88.257-beta` **no se mueve**. La corrección
se publica en `v2.88.258-beta`, que recalcula el manifiesto sobre los blobs
versionados y verifica **0 discrepancias** en el árbol de su tag; este cambio no
altera código funcional. `.257` conserva su CI verde y queda superado en
manifiesto por `.258`.

## Límites

- La certificación por CI de tag acredita el workflow sobre el commit sellado
  en el alcance declarado. **No** autoriza despliegue, activación operativa ni
  promoción AUTO/PAPER/LIVE.
- No sustituye una auditoría independiente de logs, blobs, manifiesto o
  workflow.
- `v2.88.256-beta` (`3de8e7c7`) sigue **NO CERTIFICADO** por su Release tag CI
  rojo; `.253`, `.251` y `.250` siguen **NO CERTIFICABLE**.

## Refs

- [Entrega auditoría](../../entrega-auditoria-externa-v2.88.257-beta-2026-12-28.md)
- [Notas de release](../../release-notes-v2.88.257-beta.md)
- [Evidence pack](./README.md)
- [Manifiesto SHA-256](./02-cierre-hashes.sha256.txt)
- [Sello corrector `.258`](../v2.88.258/certificacion-ci-verde.md)

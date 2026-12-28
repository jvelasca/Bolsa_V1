# Release tag CI — VERDE, tag inmóvil — `v2.88.258-beta`

**Fecha de observación:** 2026-12-28.
**Tag auditado:** `v2.88.258-beta`, tag anotado (objeto
`48590abd863791a1129df76e24655f0cfc16689f`) → commit
`b22dd457c3d7bcd479ca32a072d1b34002b0732d` (pin PAPER tras el sello
`f57a7f146070ff256759808b44926bc2ec80a363` = package `2.11.258-beta`).
**Firma criptográfica del tag:** no aplica; no había clave GPG/SSH configurada,
por lo que el tag es anotado pero **no firmado** (declarado en las notas de
release y en el expediente).
**Rama:** `feat/adr-059-2-demo-empirica`.
**`main`:** `04796120dc9148faea3963c9b0f295ce0d3a6d8b` / `v2.88.247-beta`, sin
cambios.

**El tag no se mueve.** Este documento se añade en un commit posterior de la
rama (solo docs); **no** forma parte del árbol congelado por el tag y no
invalida su manifiesto.

## Resultado

- **Release tag CI:** [run 52309333159](https://github.com/jvelasca/Bolsa_V1/actions/runs/52309333159)
  — **`success`**. `headBranch` = `v2.88.258-beta`, `headSha` =
  `b22dd457c3d7bcd479ca32a072d1b34002b0732d` (el commit exacto del tag).
  Todos los jobs requeridos terminaron en `success` en el primer attempt, sin
  cancelaciones ni reintentos; `certify` cerró en `success`.
- Artifact `release-tag-ci-summary` (ID `18057770635`), creado
  `2026-12-28T14:11:54Z`:
  `{"workflow":"release-tag-ci","tag":"v2.88.258-beta","sha":"b22dd457c3d7bcd479ca32a072d1b34002b0732d","ref":"refs/tags/v2.88.258-beta","status":"GREEN"}`.

| Job | Resultado | Job ID |
| --- | --- | --- |
| `security (gitleaks)` | `success` | 161775662102 |
| `shared (build/typecheck/test)` | `success` | 161775662073 |
| `decision-spine` | `success` | 161775661636 |
| `frontend (typecheck/lint/test/build + contract:check)` | `success` | 161775662164 |
| `python (ruff/imports/mypy/pytest offline)` | `success` | 161775662087 |
| `playwright (mock E2E)` | `success` | 161775661930 |
| `playwright (integrated AUTO S5)` | `success` | 161775662132 |
| `playwright (integrated axe)` | `success` | 161775661958 |
| `lifecycle-pg (Alembic + auth + golden restart)` | `success` | 161775662014 |
| `replay-repro (regenera el artefacto del sello desde el fixture)` | `success` | 161775662110 |
| `dr-verify (battery DB_DR / TCP CI)` | `success` | 161775662188 |
| `a7-gate (A7 C3 chaos live_a7 · dedicated real-PG)` | `success` | 161775662170 |
| `playwright (live AUTO daily chain)` | `success` | 161775662199 |
| `playwright (integrated E2E, opt-in)` | `skipped` | 161775664069 |
| `certify (aggregate + artifact)` | `success` | 161785800990 |

`lifecycle-pg` dejó en verde los bloques antes omitidos en `.256`, incluidos
Golden Day 2.0, AUTO ruta REAL del productor, universo/DÍA-D, Crash/Recovery
Day, Concurrent AUTO, HardKill recovery, crash injection matrix y multiproceso
AUTO, sin guardas `SKIPPED`. `python` pasó Ruff, import-linter, Mypy (682
ficheros, sin errores) y pytest offline.

## Manifiesto SHA-256

`02-cierre-hashes.sha256.txt` se verificó contra el árbol del tag
`v2.88.258-beta` (blobs versionados con LF, no la copia local CRLF):
**0 discrepancias**. Incluye la corrección de
`apps/api-python/scripts/v2_103_reenvio_settlements_politica.py` que en `.257`
quedó calculada sobre CRLF. `.257` conserva su CI verde y su inmutabilidad;
`.258` le supera en integridad de manifiesto sin cambiar código funcional.

## Límites

- La certificación por CI de tag acredita el workflow sobre el commit sellado
  en el alcance declarado. **No** autoriza despliegue, activación operativa ni
  promoción AUTO/PAPER/LIVE.
- No sustituye una auditoría independiente de logs, blobs, manifiesto o
  workflow.
- Gobernanza sin cambios: prerregistro **NO AUTORIZADO**, hold-out **CERRADO**,
  `activationAllowed=false`, `improvementDemonstrated=false`, 0 hipótesis
  selladas, AUTO/PAPER/LIVE OFF.
- `v2.88.256-beta` (`3de8e7c7`) sigue **NO CERTIFICADO** por su Release tag CI
  rojo; `.253`, `.251` y `.250` siguen **NO CERTIFICABLE**. `.255` fue el
  último tag certificado antes de `.257`; `.258` es ahora el último certificado.

## Refs

- [Entrega auditoría externa](../../entrega-auditoria-externa-v2.88.258-beta-2026-12-28.md)
- [Notas de release](../../release-notes-v2.88.258-beta.md)
- [Evidence pack](./README.md)
- [Validación local](./validacion-sello.md)
- [Manifiesto SHA-256](./02-cierre-hashes.sha256.txt)
- [Certificación CI previa `.257`](../v2.88.257/certificacion-ci-verde.md)

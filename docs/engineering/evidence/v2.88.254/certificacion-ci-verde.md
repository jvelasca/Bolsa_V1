# Release tag CI — VERDE, tag inmóvil — `v2.88.254-beta`

**Fecha de observación:** 2026-12-25.
**Tag auditado:** `v2.88.254-beta`, tag anotado → commit
`6da6897e7238004afa5985f889b4b7127640093b` (pin PAPER tras el sello
`9049a05b` = package `2.11.254-beta`, corrector posterior a `v2.88.253-beta`).
**Rama:** `feat/dia-d-por-valor-simulador`.
**`main`:** `04796120` / `v2.88.247-beta`, sin cambios. PR
[#133](https://github.com/jvelasca/Bolsa_V1/pull/133) permanece OPEN.

**El tag no se mueve.** Este documento se añade en un commit posterior de la
rama (solo docs); **no** forma parte del árbol congelado por el tag y no
invalida el manifiesto [`02-cierre-hashes.sha256.txt`](./02-cierre-hashes.sha256.txt),
que sigue cuadrando contra el árbol del tag.

## Resultado

- **Release tag CI:** [run 51828033868](https://github.com/jvelasca/Bolsa_V1/actions/runs/51828033868)
  — **`success`**. `headBranch` = `v2.88.254-beta`, `headSha` =
  `6da6897e7238004afa5985f889b4b7127640093b` (el commit exacto del tag).

| Job | Resultado |
| --- | --- |
| `frontend (typecheck/lint/test/build + contract:check)` | `success` |
| `playwright (mock E2E)` | `success` |
| `python (ruff/imports/mypy/pytest offline)` | `success` |
| `playwright (live AUTO daily chain)` | `success` |
| `decision-spine` | `success` |
| `shared (build/typecheck/test)` | `success` |
| `playwright (integrated AUTO S5)` | `success` |
| `a7-gate (A7 C3 chaos live_a7 · dedicated real-PG)` | `success` |
| `lifecycle-pg (Alembic + auth + golden restart)` | `success` |
| `security (gitleaks)` | `success` |
| `dr-verify (battery DB_DR / TCP CI)` | `success` |
| `replay-repro (regenera el artefacto del sello desde el fixture)` | `success` |
| `playwright (integrated axe)` | `success` |
| `playwright (integrated E2E, opt-in)` | `skipped` |
| `certify (aggregate + artifact)` | `success` |

El verde supera los bloqueos concretos de `.253` (mock E2E y `certify`) y
acredita el workflow de release sobre el commit sellado, no sobre un SHA
posterior de rama.

## Límites

- La certificación por CI de tag acredita el workflow sobre el commit sellado
  en el alcance declarado. **No** autoriza despliegue, activación operativa ni
  promoción AUTO/PAPER/LIVE.
- El [dictamen recibido](../../dictamen-v2.88.254-beta-2026-12-25.md) es una
  evaluación de la evidencia comunicada, no una auditoría independiente de
  logs, blobs, manifiesto o workflow.
- El dictamen y esta observación no cambian cálculos ni ADR-058/059;
  `Δ motor = 0` y `Δ decisión = 0`. ACS, BBVA, SAN e ITX siguen **REFUTED**.
- `v2.88.253-beta` (`95d531bc` → `5febe911`) sigue **NO CERTIFICADO**
  ([rojo](../v2.88.253/release-tag-ci-rojo.md)). `v2.88.252-beta` sigue siendo
  el último tag previo certificado; `.251` y `.250` siguen **NO CERTIFICABLE**.

## Invariantes

- **DINERO VIRTUAL.** `activationAllowed=false`. AUTO/PAPER **OFF**.
- Worker DÍA-D **OFF** por defecto de producto.
- Sin órdenes reales. Sin promoción de estrategias.
- PR #133 no fusionada. `main` = `04796120` / `v2.88.247-beta`.
- Tags `.254`, `.253`, `.252`, `.251` y `.250` inmóviles.

## Refs

- [Dictamen recibido](../../dictamen-v2.88.254-beta-2026-12-25.md)
- [Entrega auditoría](../../entrega-auditoria-externa-v2.88.254-beta-2026-12-25.md)
- [Notas de release](../../release-notes-v2.88.254-beta.md)
- [Evidence pack](./README.md)
- [Validación local del sello](./validacion-sello.md)
- [Manifiesto SHA-256](./02-cierre-hashes.sha256.txt)
- [Release tag CI rojo de `.253`](../v2.88.253/release-tag-ci-rojo.md)

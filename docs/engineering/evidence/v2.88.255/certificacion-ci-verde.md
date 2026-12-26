# Release tag CI — VERDE, tag inmóvil — `v2.88.255-beta`

**Fecha de observación:** 2026-12-26.
**Tag auditado:** `v2.88.255-beta`, tag anotado (objeto
`76da3d7c875bc3c83ac58e1f27b47025e8095f1e`) → commit
`8b64d15545b49f8921bf4e0b39a3b17c918d884e` (pin PAPER tras el sello
`57ff9e75` = package `2.11.255-beta`, auditoría externa posterior a
`v2.88.254-beta`).
**Rama:** `fix/fundamental-pit-consumption-guard-v2` (PR
[#134](https://github.com/jvelasca/Bolsa_V1/pull/134) OPEN).
**`main`:** `04796120dc9148faea3963c9b0f295ce0d3a6d8b` / `v2.88.247-beta`, sin
cambios. PR [#133](https://github.com/jvelasca/Bolsa_V1/pull/133) permanece
OPEN.

**El tag no se mueve.** Este documento se añade en un commit posterior de la
rama (solo docs); **no** forma parte del árbol congelado por el tag y no
invalida el manifiesto [`02-cierre-hashes.sha256.txt`](./02-cierre-hashes.sha256.txt),
que sigue cuadrando contra el árbol del tag.

## Resultado

- **Release tag CI:** [run 51989241257](https://github.com/jvelasca/Bolsa_V1/actions/runs/51989241257)
  — **`success`**. `headBranch` = `v2.88.255-beta`, `headSha` =
  `8b64d15545b49f8921bf4e0b39a3b17c918d884e` (el commit exacto del tag).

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

El verde acredita el workflow de release sobre el commit sellado, no sobre un
SHA posterior de rama.

## Límites

- La certificación por CI de tag acredita el workflow sobre el commit sellado
  en el alcance declarado. **No** autoriza despliegue, activación operativa ni
  promoción AUTO/PAPER/LIVE.
- Esta observación no cambia cálculos ni ADR-058/059; `Δ motor = 0` y
  `Δ decisión = 0`. `analysis_pack_v3` y `fundamental_pit_v1` siguen sin
  cablear a la ficha ni a noticias. ACS, BBVA, SAN e ITX siguen **REFUTED**.
- No sustituye una auditoría independiente de logs, blobs, manifiesto o
  workflow.
- `v2.88.254-beta` (`6da6897e`) sigue siendo el último tag previo certificado;
  `.253` (`95d531bc` → `5febe911`) sigue **NO CERTIFICADO**
  ([rojo](../v2.88.253/release-tag-ci-rojo.md)); `.251` y `.250` siguen **NO
  CERTIFICABLE**.

## Invariantes

- **DINERO VIRTUAL.** `activationAllowed=false`. AUTO/PAPER **OFF**.
- Worker DÍA-D **OFF** por defecto de producto.
- Sin órdenes reales. Sin promoción de estrategias.
- PR #133 y PR #134 no fusionadas. `main` = `04796120` / `v2.88.247-beta`.
- Tags `.255`, `.254`, `.253`, `.252`, `.251` y `.250` inmóviles.

## Refs

- [Entrega auditoría](../../entrega-auditoria-externa-v2.88.255-beta-2026-12-26.md)
- [Notas de release](../../release-notes-v2.88.255-beta.md)
- [Evidence pack](./README.md)
- [Validación local del sello](./validacion-sello.md)
- [Manifiesto SHA-256](./02-cierre-hashes.sha256.txt)
- [Certificación CI verde de `.254`](../v2.88.254/certificacion-ci-verde.md)
- [Release tag CI rojo de `.253`](../v2.88.253/release-tag-ci-rojo.md)

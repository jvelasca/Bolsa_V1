## Objeto

Package `2.11.251-beta`. Tag anotado `v2.88.251-beta` sobre `a824b15ec2d242a543dc0b8f14e579374b7cb9dc` en `feat/dia-d-por-valor-simulador`.

Corrector posterior al dictamen preliminar **NO CERTIFICABLE** de `v2.88.250-beta`. El tag `.250` **no se mueve**: sigue en `444760fa0457091efd12e1c09efb2605c9fb951b`.

PR [#133](https://github.com/jvelasca/Bolsa_V1/pull/133) permanece OPEN. `main` no se mueve.

**DINERO VIRTUAL.** `activationAllowed=false`. AUTO/PAPER OFF. Worker DÍA-D OFF por defecto de producto.

Este sello **no** es una certificacion independiente. El commit no esta firmado.

## Checkout

```bash
git clone https://github.com/jvelasca/Bolsa_V1.git
cd Bolsa_V1
git fetch --tags
git checkout v2.88.251-beta
```

Un clon por defecto entrega `main`, que sigue en `.247`. El objeto de auditoria es el **tag**.

Punto de entrada: [`docs/engineering/entrega-auditoria-externa-v2.88.251-beta-2026-12-22.md`](https://github.com/jvelasca/Bolsa_V1/blob/v2.88.251-beta/docs/engineering/entrega-auditoria-externa-v2.88.251-beta-2026-12-22.md)

Diff: `v2.88.250-beta` → `v2.88.251-beta`.

## Que cierra respecto a `.250`

- Playwright mock: preflight PIT certificable y caso negativo. Fail-closed intacto. El job `playwright (mock E2E)` del tag `.251` termino en **success** (`187 passed`, `87 skipped`).
- lifecycle-pg A9/zero-human: modo/precio pineados y seed FA PIT. Esos tests pasaron en el lote lifecycle del tag. El gate FA no se relajo.
- Worker DIA-D visible; POST `/api/dia-d-sim/runs` 409 si no puede procesar.
- Arranque `/api/health/ready` y latidos de scheduler/cola.
- Lanzador Qt versionado. Iniciar APP = `node scripts/run-dev.mjs`.
- Limpieza BBVA atomica. Este acto no ejecuta `--apply`.

## Dictamen economico

ACS, BBVA, SAN e ITX siguen **REFUTED**. Este corrector no reabre ese dictamen.

## CI de la rama en `a824b15e`

- Python CI push: https://github.com/jvelasca/Bolsa_V1/actions/runs/51061625824 **success**
- Python CI PR: https://github.com/jvelasca/Bolsa_V1/actions/runs/51061638104 **success**
- Frontend CI PR: https://github.com/jvelasca/Bolsa_V1/actions/runs/51061638148 **success**

Esos workflows de rama **no** sustituyen el Release tag CI.

## Release tag CI — ROJO, tag inmovil

Run: https://github.com/jvelasca/Bolsa_V1/actions/runs/51065087212 **failure**

SHA auditado: `a824b15ec2d242a543dc0b8f14e579374b7cb9dc`. El tag **no se mueve**. Un corrector seria un sello posterior.

Jobs en rojo:

- `lifecycle-pg`: el lote A9/zero-human paso (`247 passed`). El paso Golden Day 2.0 fallo: `2 failed, 1 passed`. `test_golden_day_v2_real_process_opens_and_closes_the_book_pg` y `test_golden_day_v2_real_price_process_opens_and_closes_the_book_pg` abrieron `0 de 3` posiciones con `buy_orders=0`. En `.250` ese paso **no llego a ejecutarse** porque el lote A9 fallo antes. El fixture Golden Day del tag siembra sector y ADV, pero no `statementPack` PIT; sin pack el BUY se veta por `fa_pit_missing`. Los pasos posteriores del job quedaron skipped y sus guardas anti-skip fallaron.
- `certify (aggregate + artifact)`: failure por `lifecycle-pg`.

Jobs en verde incluyen `playwright (mock E2E)`, frontend, python offline, replay-repro, gitleaks, live AUTO daily chain, AUTO S5, axe, a7-gate, shared, decision-spine y dr-verify.

## Que no certifica

No es certificacion independiente ni rentabilidad demostrada. No reproduce la BD local. No fusiona a `main`. No autoriza operativa real. Recapturas PNG, borrador BBVA, `.env` y `.venv` del lanzador quedan fuera.

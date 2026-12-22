## Objeto

Package `2.11.251-beta`. Tag anotado `v2.88.251-beta` sobre `feat/dia-d-por-valor-simulador`.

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

- Playwright mock: preflight PIT certificable y caso negativo. Fail-closed intacto.
- lifecycle-pg: modo/precio pineados y seed FA PIT. Gate FA no relajado.
- Worker DIA-D visible; POST `/api/dia-d-sim/runs` 409 si no puede procesar.
- Arranque `/api/health/ready` y latidos de scheduler/cola.
- Lanzador Qt versionado. Iniciar APP = `node scripts/run-dev.mjs`.
- Limpieza BBVA atomica. Este acto no ejecuta `--apply`.

## Dictamen economico

ACS, BBVA, SAN e ITX siguen **REFUTED**. Este corrector no reabre ese dictamen.

## CI

El certificador es el **Release tag CI** de `v2.88.251-beta`. El CI de rama se espera antes de etiquetar. Si el tag sale rojo, **no se mueve**.

## Que no certifica

No es certificacion independiente ni rentabilidad demostrada. No reproduce la BD local. No fusiona a `main`. No autoriza operativa real. Recapturas PNG, borrador BBVA, `.env` y `.venv` del lanzador quedan fuera.

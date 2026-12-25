## Objeto

Package `2.11.252-beta`. Tag anotado `v2.88.252-beta` sobre `feat/dia-d-por-valor-simulador`.

Corrector posterior al dictamen preliminar **NO CERTIFICABLE / NO CERRADO** de `v2.88.251-beta`. El tag `.251` **no se mueve**: sigue en `a824b15ec2d242a543dc0b8f14e579374b7cb9dc`. El tag `.250` **no se mueve**: sigue en `444760fa0457091efd12e1c09efb2605c9fb951b`.

PR [#133](https://github.com/jvelasca/Bolsa_V1/pull/133) permanece OPEN. `main` no se mueve.

**DINERO VIRTUAL.** `activationAllowed=false`. AUTO/PAPER OFF. Worker DÍA-D OFF por defecto de producto.

Este sello **no** es una certificacion independiente. El commit no esta firmado.

## Checkout

```bash
git clone https://github.com/jvelasca/Bolsa_V1.git
cd Bolsa_V1
git fetch --tags
git checkout v2.88.252-beta
```

Un clon por defecto entrega `main`, que sigue en `.247`. El objeto de auditoria es el **tag**.

Punto de entrada: [`docs/engineering/entrega-auditoria-externa-v2.88.252-beta-2026-12-22.md`](https://github.com/jvelasca/Bolsa_V1/blob/v2.88.252-beta/docs/engineering/entrega-auditoria-externa-v2.88.252-beta-2026-12-22.md)

Diff: `v2.88.251-beta` → `v2.88.252-beta`.

## Que cierra respecto a `.251`

- Golden Day 2.0: el fixture del proceso scheduler siembra `statementPack` PIT as-of. El gate `fa_pit_missing` no se relaja.
- El mismo helper cubre Crash/Recovery, Concurrent, Multiprocess, DÍA-D trace, identity battery y ESTUDIO chain.

## Dictamen economico

ACS, BBVA, SAN e ITX siguen **REFUTED**. Este corrector no reabre ese dictamen.

## CI

El certificador es el **Release tag CI** de `v2.88.252-beta`. El CI de rama se espera antes de etiquetar. Si el tag sale rojo, **no se mueve**. Hasta que ese workflow termine en verde, Golden Day no se declara corregido.

## Que no certifica

No es certificacion independiente ni rentabilidad demostrada. No reproduce la BD local. No fusiona a `main`. No autoriza operativa real. Recapturas PNG, borrador BBVA, `.env` y `.venv` del lanzador quedan fuera. `.250` y `.251` siguen no certificables.

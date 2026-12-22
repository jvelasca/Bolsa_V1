## Objeto

Package `2.11.250-beta`. Tag anotado `v2.88.250-beta` sobre `444760fa0457091efd12e1c09efb2605c9fb951b` en `feat/dia-d-por-valor-simulador`.

Primer tag GitHub posterior a `v2.88.247-beta` (`04796120`). Los packages `2.11.248-beta` y `2.11.249-beta` existieron en la rama **sin tag**.

PR [#133](https://github.com/jvelasca/Bolsa_V1/pull/133) permanece OPEN. `main` no se mueve.

**DINERO VIRTUAL.** `activationAllowed=false`. AUTO/PAPER OFF.

Este sello **no** es una certificacion independiente. El commit no esta firmado.

## Checkout

```bash
git clone https://github.com/jvelasca/Bolsa_V1.git
cd Bolsa_V1
git fetch --tags
git checkout v2.88.250-beta
```

Un clon por defecto entrega `main`, que sigue en `.247`. El objeto de auditoria es el **tag**.

Punto de entrada: [`docs/engineering/entrega-auditoria-externa-v2.88.250-beta-2026-12-22.md`](https://github.com/jvelasca/Bolsa_V1/blob/v2.88.250-beta/docs/engineering/entrega-auditoria-externa-v2.88.250-beta-2026-12-22.md)

Diff: `v2.88.247-beta` → `v2.88.250-beta`.

## Dictamen economico

ACS, BBVA, SAN e ITX cierran **REFUTED**. El +22,54 % de BBVA Modo B concentrado supera el umbral interno +15 % y **no autoriza promocion**. 35 BME listos; 45 no-BME bloqueados con Sin dato todavia.

## CI de la rama en `444760fa`

- Frontend CI push: https://github.com/jvelasca/Bolsa_V1/actions/runs/51044392834 **success**
- Frontend CI PR: https://github.com/jvelasca/Bolsa_V1/actions/runs/51044402410 **success**
- Python CI push: https://github.com/jvelasca/Bolsa_V1/actions/runs/51044392826 **success**
- Python CI PR: https://github.com/jvelasca/Bolsa_V1/actions/runs/51044402385 **success**
- Gitleaks / Optimize lab / Fase 2 scientific: success en la tanda de este push

HEAD previo `63c6cad6` tenia Frontend CI **ROJO** ([run 51021239285](https://github.com/jvelasca/Bolsa_V1/actions/runs/51021239285)). El corrector de Vitest esta en `c075b84b`.

Esos workflows de push **no** sustituyen el Release tag CI.

## Release tag CI — ROJO, tag inmovil

Run: https://github.com/jvelasca/Bolsa_V1/actions/runs/51045833600 **failure**

El tag **no se mueve**. Un corrector seria un sello posterior. Dictamen preliminar externo recibido: **NO CERTIFICABLE**.

Jobs en rojo:

- `lifecycle-pg`: 3 failed / 244 passed. `test_auto_scheduler_real_pg_zero_human_intervention` (TurnReport vetoes=1, opened=0); `test_a9_scheduler_process_full_day_pg_zero_human` (sin ExecutionEvents); `test_a9_scheduler_process_restart_with_open_protected_position_pg` (no abrio BUY). Esos tests de proceso scheduler solo corren en Release tag CI, no en Python CI de la rama.
- `playwright (mock E2E)`: 7 failed / 179 passed. El boton `value-dia-d-sim-launch` permanece `disabled` (fail-closed del preflight PIT). Frontend CI de la rama no ejecuta este Playwright mock.
- `certify (aggregate + artifact)`: failure por los jobs anteriores.

Jobs en verde incluyen freeze PAPER, frontend, python offline, replay-repro, gitleaks, live AUTO daily chain, AUTO S5 y axe.

## Que no certifica

No es certificacion independiente ni rentabilidad demostrada. No reproduce la BD local. No fusiona a `main`. No autoriza operativa real. El lanzador Qt y cambios locales de arranque quedan fuera del tag `.250`.

## Objeto

Package `2.11.253-beta`. Tag anotado `v2.88.253-beta` sobre
`feat/dia-d-por-valor-simulador`.

Sello de auditoría externa del cierre comunicado del plan incremental de
medición ficha ADR-058/059 (fases 1–11). Publica en GitHub el árbol de trabajo
acumulado desde `v2.88.252-beta`, su expediente y el inventario pre-sello con
estado Git y huellas SHA-256. No fusiona PR
[#133](https://github.com/jvelasca/Bolsa_V1/pull/133) y no mueve `main`.

Los tags históricos no se mueven:

- `v2.88.252-beta` → `c85ff9a13b570d5500d2d59abe22d01a142d47f4`.
- `v2.88.251-beta` → `a824b15ec2d242a543dc0b8f14e579374b7cb9dc`.
- `v2.88.250-beta` → `444760fa0457091efd12e1c09efb2605c9fb951b`.

**DINERO VIRTUAL.** `activationAllowed=false`. AUTO/PAPER OFF. Worker DÍA-D OFF
por defecto de producto. **ADR-059.2 CERRADA**: no se inicia optimización ni
formulación de hipótesis.

Este sello **no** es una certificación independiente. El commit no está firmado.

## Checkout

```bash
git clone https://github.com/jvelasca/Bolsa_V1.git
cd Bolsa_V1
git fetch --tags
git checkout v2.88.253-beta
```

Un clon por defecto entrega `main`, que sigue en `.247`. El objeto de auditoría
es el **tag** `v2.88.253-beta`.

Punto de entrada:
[`docs/engineering/entrega-auditoria-externa-v2.88.253-beta-2026-12-24.md`](https://github.com/jvelasca/Bolsa_V1/blob/v2.88.253-beta/docs/engineering/entrega-auditoria-externa-v2.88.253-beta-2026-12-24.md)

Diff: `v2.88.252-beta` → `v2.88.253-beta`.

## Qué cierra respecto a `.252`

1. Medición ADR-058: calendario/venue y ventanas corregidos, `threshold_first`
   con `1h` cuenta como cierre adverso y encadena racha, sondas reproducibles
   5/5.
2. Scorecard versionado por motor, perfil, activo, timeframe y periodo; `-1R`
   adverso de fichas inconclusas informado aparte.
3. Perfil versionado inmutable con ACK y rollback multinivel (migración `086`).
4. Integración diagnóstico-simulador con episodios no solapados; integración
   automática desactivada.
5. Noticias por proxy gobernado con contrato validado; payload inválido queda
   inconcluso y no altera porcentajes técnicos.
6. Backlog versionado del pack (RSI en serie plana, confirmación ZigZag,
   trazabilidad OHLC/sesión/`availableAt` de pivots): documentado, no ejecutado;
   pack v2 y goldens v2 intactos.
7. Puerta ADR-059.2 cerrada, con criterios de entrada y prohibiciones
   explícitas.

## Evidencia de cierre

- Pytest focalizado (ficha, goldens, learning feed, improvement, scorecard,
  aplicación y noticias): **115 passed in 7.55s**.
- Suite completa `packages/py/application/tests`: **4071 passed, 5 skipped in
  250.30s** (exit_code 0).
- Sondas `scripts/verify/verify_technical_analysis_measurement.py`: **5/5
  `ok: true`**.
- Web: `pnpm --filter @bolsa/web typecheck` exit 0; `lint` exit 0;
  `vitest run src/features/trading/operativa-analisis-diario.test.tsx`:
  **4 passed**.
- Hashes de cierre: `02-cierre-hashes.sha256.txt` (intacto) cuadra con el
  commit de cierre `53fe1370` (**0 discrepancias**); tras los fixes exigidos por
  CI (Ruff, orden de imports en 4 de esos ficheros), el árbol sellado se
  verifica con `evidence/v2.88.253/02-cierre-hashes.post-ci-fix.sha256.txt`
  (**0 discrepancias**).
- Inventario pre-sello
  [`evidence/v2.88.253/inventario-pre-sello.md`](./evidence/v2.88.253/inventario-pre-sello.md):
  **380 entradas** (61 `M`, 319 `??`) con estado Git y SHA-256; 12 PNG
  recapturados restaurados a los bytes de `.252` y borrador BBVA fuera del
  commit.

Revalidación y correcciones CI (2026-12-24):
[`evidence/v2.88.253/validacion-sello.md`](./evidence/v2.88.253/validacion-sello.md)
— **115 passed in 7.93s**, **4071 passed, 5 skipped in 207.31s**, **5/5
sondas `ok: true`**, web `typecheck`/`lint` exit 0, tarjeta **4 passed**.
El primer CI de rama (`Python CI` 51545752119 / `Frontend CI` 51545752130)
quedó rojo por 10 `I001` de Ruff, guardias de head Alembic aún en `085`,
contrato OpenAPI desactualizado y el ratchet de formato web (131 > 130 por 7
`.toFixed(2)` en la ficha); corregidos en commit posterior (Ruff 0,
lint-imports 4/4, mypy 679 ficheros, 117 y 115 passed focalizados + guarda
Alembic, `contract:check` OK, ficha migrada a `formatNumberWith` con total
124 <= 130, typecheck/lint verdes, suite web completa 427 archivos / 3240
tests passed). Manifiesto post-fix:
[`evidence/v2.88.253/02-cierre-hashes.post-ci-fix.sha256.txt`](./evidence/v2.88.253/02-cierre-hashes.post-ci-fix.sha256.txt)
(**0 discrepancias**).

Detalle: [`evidence/medicion-ficha-correcciones-2026-12-24/02-cierre-plan-incremental.md`](./evidence/medicion-ficha-correcciones-2026-12-24/02-cierre-plan-incremental.md).

## Dictamen económico

ACS, BBVA, SAN e ITX siguen **REFUTED**. Este sello no reabre ese dictamen ni
demuestra rentabilidad.

## Qué no debe darse por cumplido

- Aprendizaje generalizable: **no demostrado**.
- Mejora progresiva de la tasa de éxito: **no demostrada**.
- Optimización acreditada por activo y régimen: **no acreditada**.
- ADR-059.2: **cerrada**, no abierta; sin muestra cerrada suficiente ni
  autorización expresa en el último corte declarado (`closedOperable=0`).
- RSI, ZigZag y pivots: siguen en **backlog versionado**, no resueltos.
- No sustituye una auditoría independiente del SHA, ficheros y ejecuciones.
- No reproduce la BD local ni aplica migraciones sobre `bolsa_v1`.
- No autoriza operativa real, AUTO, PAPER o LIVE.

## CI de la rama en `5febe911`

- Python CI push: [51657843190](https://github.com/jvelasca/Bolsa_V1/actions/runs/51657843190) **success**
- Frontend CI push: [51657843216](https://github.com/jvelasca/Bolsa_V1/actions/runs/51657843216) **success**
- Optimize lab push: [51657843219](https://github.com/jvelasca/Bolsa_V1/actions/runs/51657843219) **success**
- Fase 2 scientific push: [51657843191](https://github.com/jvelasca/Bolsa_V1/actions/runs/51657843191) **success**
- PR: Python [51657851617](https://github.com/jvelasca/Bolsa_V1/actions/runs/51657851617), Frontend
  [51657851624](https://github.com/jvelasca/Bolsa_V1/actions/runs/51657851624),
  Gitleaks [51657851703](https://github.com/jvelasca/Bolsa_V1/actions/runs/51657851703),
  Fase 2 [51657851639](https://github.com/jvelasca/Bolsa_V1/actions/runs/51657851639),
  Optimize lab [51657851739](https://github.com/jvelasca/Bolsa_V1/actions/runs/51657851739)
  — todos **success**.

Esos workflows de rama **no sustituyen** el Release tag CI.

## Release tag CI — ROJO, tag inmóvil

Run: [51751527722](https://github.com/jvelasca/Bolsa_V1/actions/runs/51751527722) **failure**

SHA auditado: `5febe911b1c124a5a0c598cc578ea3b3824f87ec` (pin PAPER tras el
cierre `2e2bc437`). El tag **no se mueve**; un corrector sería un sello
posterior. `v2.88.252-beta` sigue siendo el último tag con Release tag CI verde;
`.250` y `.251` siguen **NO CERTIFICABLE**.

Jobs en rojo:

- `frontend (typecheck/lint/test/build + contract:check)`: `Test web` con
  **1 failed | 3239 passed (3240)**; timeout de 5000 ms en
  `src/features/auto-monitor/dia-d-auto-run.test.tsx:119`.
  `Contract check` y `Build web` quedaron skipped. El mismo SHA pasó Frontend
  CI en rama ([51657843216](https://github.com/jvelasca/Bolsa_V1/actions/runs/51657843216))
  y en el push del tag ([51751527712](https://github.com/jvelasca/Bolsa_V1/actions/runs/51751527712)).
- `playwright (mock E2E)`: **10 failed, 1 flaky, 87 skipped, 177 passed**
  (23.7 m). Fallan escenarios mock de Mercado/DECISIÓN
  (`gp-e2e-mercado-dia-d-access-feedback-mock.spec.ts` y
  `gp-s5-rediseno-s1-s4.spec.ts`) que esperan
  `operativa-recomendacion-principal` o `market-structure-readout`. Causa
  identificada: la ficha nueva consulta `/api/instruments/:id/technical-analysis`;
  el catch-all mock responde `{ data: [] }` por defecto, la ficha no valida esa
  forma y accede a `publication.direction` sobre `undefined`, rompiendo el
  render mock. Es una regresión de contrato mock/ficha que solo ejerce el
  Release tag CI.
- `certify (aggregate + artifact)`: failure por los dos jobs anteriores.

Además, el push del tag `Python CI`
([51751527682](https://github.com/jvelasca/Bolsa_V1/actions/runs/51751527682))
falló `quality`/`Pytest` con `1 failed, 7999 passed, 104 skipped` en
`test_index_membership_join_leave.py::test_sync_subscribed_runs_only_ready_catalog_lists`
(`assert 1 == 2`), mientras el mismo SHA pasó Python CI en la rama
([51657843190](https://github.com/jvelasca/Bolsa_V1/actions/runs/51657843190)).

El resto de jobs del Release tag CI quedó en verde: security, shared,
decision-spine, python offline, lifecycle-pg, replay-repro, dr-verify,
a7-gate, playwright S5/Axe/live AUTO daily, entre otros. Detalle completo:
[`evidence/v2.88.253/release-tag-ci-rojo.md`](./evidence/v2.88.253/release-tag-ci-rojo.md)
(commit posterior de la rama; no forma parte del árbol del tag).

Hasta que un sello posterior tenga Release tag CI verde, `v2.88.253-beta` **no
se declara certificado** por el CI del tag.

## Excluido del sello

Recapturas PNG `06`–`11` del 2026-12-19 y PNG de Mercado 2026-12-21 (restauradas
a los bytes publicados en `.252`), borrador
`bbva-comentario-auditoria-externa-2026-12-21.md`, `.env`, `apps/launcher/.venv`
y logs/cachés locales.

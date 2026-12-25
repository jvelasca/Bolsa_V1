# Release tag CI — ROJO, tag inmóvil — `v2.88.253-beta`

**Fecha de observación:** logs del run de 2026-12-25 UTC.  
**Tag auditado:** `v2.88.253-beta` (objeto anotado `95d531bc`, commit
`5febe911b1c124a5a0c598cc578ea3b3824f87ec`, pin PAPER tras el cierre
`2e2bc437e5ac72116682ecd041c23d28d37935da`).  
**Rama:** `feat/dia-d-por-valor-simulador`. **El tag no se mueve.** Este
documento se añade en un commit posterior de la rama (solo docs); no forma
parte del árbol congelado por el tag.

## Resultado

- **Release tag CI:** [run 51751527722](https://github.com/jvelasca/Bolsa_V1/actions/runs/51751527722)
  — [**failure**](https://github.com/jvelasca/Bolsa_V1/actions/runs/51751527722).
- **Push del tag — Python CI:** [run 51751527682](https://github.com/jvelasca/Bolsa_V1/actions/runs/51751527682)
  — **failure**.
- **Push del tag — Frontend CI:** [run 51751527712](https://github.com/jvelasca/Bolsa_V1/actions/runs/51751527712)
  — **success**.
- **Push del tag — Optimize lab:** [run 51751527679](https://github.com/jvelasca/Bolsa_V1/actions/runs/51751527679)
  — **success**.
- **Push del tag — Fase 2 scientific:** [run 51751527681](https://github.com/jvelasca/Bolsa_V1/actions/runs/51751527681)
  — **success**.

El **CI de rama** del mismo SHA sí terminó en verde antes de etiquetar:

| Workflow | Push de rama | Pull request |
| --- | --- | --- |
| Python CI | [51657843190](https://github.com/jvelasca/Bolsa_V1/actions/runs/51657843190) success | [51657851617](https://github.com/jvelasca/Bolsa_V1/actions/runs/51657851617) success |
| Frontend CI | [51657843216](https://github.com/jvelasca/Bolsa_V1/actions/runs/51657843216) success | [51657851624](https://github.com/jvelasca/Bolsa_V1/actions/runs/51657851624) success |
| Gitleaks | — | [51657851703](https://github.com/jvelasca/Bolsa_V1/actions/runs/51657851703) success |
| Fase 2 scientific | [51657843191](https://github.com/jvelasca/Bolsa_V1/actions/runs/51657843191) success | [51657851639](https://github.com/jvelasca/Bolsa_V1/actions/runs/51657851639) success |
| Optimize lab | [51657843219](https://github.com/jvelasca/Bolsa_V1/actions/runs/51657843219) success | [51657851739](https://github.com/jvelasca/Bolsa_V1/actions/runs/51657851739) success |

Los workflows de rama **no sustituyen** el Release tag CI.

## Release tag CI — jobs en rojo

El agregado `certify (aggregate + artifact)` terminó en `failure` con:

```text
security=success
shared=success
spine=success
frontend=failure
python=success
playwright-mock=failure
playwright-integrated-auto-s5=success
playwright-integrated-axe=success
lifecycle-pg=success
replay-repro=success
dr-verify=success
a7-gate=success
```

### 1. `frontend (typecheck/lint/test/build + contract:check)`

- `Typecheck web`: success.
- `Lint web`: success.
- `Test web`: **failure**. Resumen: `1 failed | 426 passed (427)` archivos y
  `1 failed | 3239 passed (3240)` tests.
- Test fallido:
  `src/features/auto-monitor/dia-d-auto-run.test.tsx > DiaDAutoPanel — ejecutar
  DÍA-D ahora > encola el job y muestra fase/porcentaje del MISMO job`:
  `Error: Test timed out in 5000ms` en la línea `119`.
- `Contract check (no gen)` y `Build web`: skipped por el fallo anterior.
- El mismo Frontend CI del push de rama (`51657843216`) y el del push del tag
  (`51751527712`) terminaron en `success`. El fallo observado en el Release tag
  CI es un **timeout de test** (flaky bajo carga), no una aserción funcional de
  la ficha.

### 2. `playwright (mock E2E)`

Resumen: **10 failed, 1 flaky, 87 skipped, 177 passed (23.7m)**.

Fallos (todos en escenarios mock de Mercado/DECISIÓN):

- `e2e/gp-e2e-mercado-dia-d-access-feedback-mock.spec.ts` líneas 771 y 819
  (`maximizada 1440×900` y `estrecha 403×900`): faltan
  `operativa-recomendacion-principal` / resumen visible.
- `e2e/gp-s5-rediseno-s1-s4.spec.ts`: los 6 escenarios de línea 67
  (`S5.favorable_sin_posicion`, `S5.posicion_con_respaldo`,
  `S5.posicion_sin_respaldo`, `S5.sin_datos`, `S5.entrada_bloqueada`,
  `S5.salida_con_entradas_bloqueadas`), línea 173 (`S5.responsive`) y línea 247
  (`S5.S2`): timeout esperando
  `getByTestId("operativa-recomendacion-principal")` (25 s en
  `e2e/helpers/s5-decision-scenarios.ts:364`) o
  `getByTestId("market-structure-readout")` (20 s).
- Flaky: `e2e/gp-v190-mercado-chart-operativa-mock.spec.ts:227`
  (`GP-V190-04: zoom...`); pasó en el retry, no está entre los 10 fallidos.

**Causa técnica identificada por inspección del árbol y del mock:**

- La ficha nueva `apps/web/src/features/trading/technical-analysis-card.tsx`
  consulta `GET /api/instruments/:id/technical-analysis` cuando se monta en
  `OperativaAnalisisDiario`.
- El catch-all de mocks `installApiMocks` (`apps/web/e2e/helpers/e2e-mock-installers.ts`)
  delega en `routeBody` (`apps/web/e2e/helpers/e2e-mock-routes.ts`), que no
  conoce la ruta nueva y cae al default `return { data: [] }` (línea ~1903).
- `TechnicalAnalysisCard` toma `const card = query.data.data` (`[]` es truthy),
  luego `const publication = card.publication` (`undefined`) y accede a
  `publication.direction`/`publication.mediasMovilesPct` sin guarda de forma,
  provocando un `TypeError` de render que tumba la vista mock donde se esperan
  `operativa-recomendacion-principal` y `market-structure-readout`.
- Es una regresión de contrato mock/ficha que **solo** ejercita el Release tag
  CI; los workflows de rama no ejecutan `playwright (mock E2E)`. No se corrige
  en este sello porque el tag es inmóvil; corresponde a un sello posterior.

### 3. `certify (aggregate + artifact)`

- `Fail if any required job failed`: failure por `frontend` y
  `playwright-mock`; `Write summary artifact` y `upload-artifact` skipped.

### 4. Push del tag — `Python CI` (run 51751527682)

- Job `quality` / paso `Pytest`: **failure**.
- `1 failed, 7999 passed, 104 skipped` en 193.89 s.
- Fallo:
  `packages/py/application/tests/test_index_membership_join_leave.py::test_sync_subscribed_runs_only_ready_catalog_lists`
  — `AssertionError: assert 1 == 2`.
- El mismo SHA pasó `Python CI` en la rama (push `51657843190` y PR
  `51657851617`). Es un fallo aislado/no reproducible en el CI de rama.

## Consecuencia

- El tag anotado `v2.88.253-beta` permanece en
  `5febe911b1c124a5a0c598cc578ea3b3824f87ec`; **no se reescribe ni se mueve**.
- El sello `.253` **no se declara certificado** por el Release tag CI.
- `v2.88.252-beta` sigue siendo el último tag con Release tag CI en verde;
  `.250` y `.251` continúan **NO CERTIFICABLE** por CI de tag rojo.
- Cualquier corrección debe publicarse como sello posterior (nuevo tag), sin
  alterar los tags históricos.

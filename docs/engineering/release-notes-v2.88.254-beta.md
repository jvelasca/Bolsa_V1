## Objeto

Package `2.11.254-beta`. Tag anotado `v2.88.254-beta` sobre
`feat/dia-d-por-valor-simulador`.

Sello corrector posterior a `v2.88.253-beta` (**NO CERTIFICADO** por su Release
tag CI rojo). El tag `v2.88.253-beta` (objeto `95d531bc` → commit
`5febe911b1c124a5a0c598cc578ea3b3824f87ec`) **no se mueve**. No fusiona PR
[#133](https://github.com/jvelasca/Bolsa_V1/pull/133) y no mueve `main`
(`04796120`, tag `v2.88.247-beta`).

Tags históricos inmóviles:

- `v2.88.252-beta` → `c85ff9a13b570d5500d2d59abe22d01a142d47f4` (último tag con
  Release tag CI verde).
- `v2.88.251-beta` → `a824b15ec2d242a543dc0b8f14e579374b7cb9dc` (**NO
  CERTIFICABLE**).
- `v2.88.250-beta` → `444760fa0457091efd12e1c09efb2605c9fb951b` (**NO
  CERTIFICABLE**).

**DINERO VIRTUAL.** `activationAllowed=false`. AUTO/PAPER **OFF**. Worker DÍA-D
**OFF** por defecto de producto. Alembic head `086_analysis_profile_versions`;
sin migraciones aplicadas sobre `bolsa_v1` en este ciclo.

Este sello **no** es una certificación independiente. El commit no está firmado.

## Checkout

```bash
git clone https://github.com/jvelasca/Bolsa_V1.git
cd Bolsa_V1
git fetch --tags
git checkout v2.88.254-beta
```

Un clon por defecto entrega `main`, que sigue en `.247`. El objeto de auditoría
es el **tag** `v2.88.254-beta`.

Punto de entrada:
[`docs/engineering/entrega-auditoria-externa-v2.88.254-beta-2026-12-25.md`](https://github.com/jvelasca/Bolsa_V1/blob/v2.88.254-beta/docs/engineering/entrega-auditoria-externa-v2.88.254-beta-2026-12-25.md)

Diff de referencia: `v2.88.253-beta` → `v2.88.254-beta`.

## Qué corrige respecto a `.253`

1. **Contrato API fijado con test.** Nuevo
   `apps/api-python/tests/test_instrument_technical_analysis_route.py` (5 casos):
   `GET /api/instruments/{id}/technical-analysis` devuelve siempre
   `{"data": { ..., "publication": { ... } }}` tanto en ficha medida como en
   `unmeasured` (con `publication.gaps`), y responde `404`/`422`. Se documenta
   que `{"data": []}` **no** es contrato.
2. **`TechnicalAnalysisCard` resiliente.** Distingue publicación existente,
   ausencia de publicación (`technical-analysis-no-publication`), respuesta
   vacía o malformada (`technical-analysis-empty`) y error de API
   (`technical-analysis-error`). No accede a `publication` sin guarda ni
   confunde ausencia con análisis neutro. Regresiones en
   `apps/web/src/features/trading/technical-analysis-card.test.tsx` (4 casos).
3. **Mock E2E fiel.** `routeBody` en `apps/web/e2e/helpers/e2e-mock-routes.ts`
   responde a `GET /api/instruments/:id/technical-analysis` con el shape real
   `unmeasured` y sus `gaps`, sin inventar dirección ni señal; ya no cae al
   fallback `{ data: [] }`.
4. **Timeout de `dia-d-auto-run.test.tsx`.** Los tests que usan `SLOW_CI`
   (10 s) declaran `TEST_TIMEOUT = 15_000` por test, sin subir el timeout
   global de Vitest. Cinco repeticiones bajo carga CPU terminaron `0` fallos.
5. **Aislamiento Python.** `test_sync_subscribed_runs_only_ready_catalog_lists`
   sustituye `default_constituent_provider()` por un stub async determinista
   (IBEX35/SPX listos, resto `None`), eliminando la descarga real de SPX y la
   flakiness de red. Diez repeticiones `0` fallos.

## Validación local

- Python: `ruff` **All checks passed**; `lint-imports` **4/4 KEPT** (790
  ficheros, 4677 dependencias); `mypy` **679 ficheros** sin errores;
  `pytest` aplicación + guardia de bump + contrato de ficha + goldens de
  tarjeta/scorecard: **4121 passed in 228.22s**.
- Web: `typecheck` exit 0; `lint` exit 0; suite completa **428 archivos / 3244
  tests passed**; `contract:check` **OK**; `build` OK.
- Playwright mock afectado: `gp-s5-rediseno-s1-s4.spec.ts` **11 passed**;
  `gp-e2e-mercado-dia-d-access-feedback-mock.spec.ts` **4 passed**.
- Evidencia y manifiesto:
  [`evidence/v2.88.254/README.md`](./evidence/v2.88.254/README.md),
  [`validacion-sello.md`](./evidence/v2.88.254/validacion-sello.md) y
  [`02-cierre-hashes.sha256.txt`](./evidence/v2.88.254/02-cierre-hashes.sha256.txt).

## Release tag CI

El certificador remoto es el **Release tag CI de `v2.88.254-beta` sobre su SHA
exacto**. Hasta que ese workflow termine en verde, este sello **no se declara
certificado por CI de tag**. `v2.88.253-beta` permanece **NO CERTIFICADO** por
su Release tag CI rojo
([`evidence/v2.88.253/release-tag-ci-rojo.md`](./evidence/v2.88.253/release-tag-ci-rojo.md)).

## Límites declarados

- No cambia cálculos ni ADR-058/059; `Δ motor = 0` y `Δ decisión = 0`.
- No demuestra aprendizaje generalizable, mejora progresiva de la tasa ni
  optimización acreditada por activo/régimen.
- ACS, BBVA, SAN e ITX siguen **REFUTED**.
- No sustituye una auditoría independiente del SHA, ficheros y ejecuciones.
- No reproduce la BD local ni aplica migraciones sobre `bolsa_v1`.
- No autoriza operativa real, AUTO, PAPER o LIVE.

## Excluido del sello

Recapturas PNG de Mercado/DECISIÓN y S5 (restauradas a los bytes publicados en
`.252`), borrador
`bbva-comentario-auditoria-externa-2026-12-21.md`, `.env`,
`apps/launcher/.venv` y logs/cachés locales.

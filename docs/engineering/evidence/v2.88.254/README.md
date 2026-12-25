# Evidence pack — `v2.88.254-beta` / package `2.11.254-beta`

**Fecha:** 2026-12-25

**Ámbito:** sello corrector posterior a `v2.88.253-beta` (tag inmóvil y **NO
CERTIFICADO** por Release tag CI rojo). Corrige contrato de ficha técnica, mock
E2E, timeout de test y aislamiento de red en tests Python.

**Rama:** `feat/dia-d-por-valor-simulador`. **`main` no se mueve.** PR
[#133](https://github.com/jvelasca/Bolsa_V1/pull/133) permanece OPEN.
**Tags históricos inmóviles:** `v2.88.253-beta` (`95d531bc` → `5febe911`),
`v2.88.252-beta` (`c85ff9a1`) sigue siendo el último certificado; `.251` y
`.250` siguen **NO CERTIFICABLE**.

## Qué sella

1. **Contrato real de la ficha.** Test de contrato HTTP en
   `apps/api-python/tests/test_instrument_technical_analysis_route.py` para
   ficha medida, `unmeasured` (con `publication.gaps`), `reanalyze`, `404` y
   `422`. Deja documentado que `{"data": []}` no es contrato.
2. **Tarjeta resiliente.** `TechnicalAnalysisCard` separa publicación
   existente, ausencia de publicación
   (`technical-analysis-no-publication`), respuesta vacía/malformada
   (`technical-analysis-empty`) y error de API (`technical-analysis-error`),
   sin leer `publication` sin guarda ni confundir ausencia con neutro. 4
   regresiones nuevas en `technical-analysis-card.test.tsx`.
3. **Mock E2E fiel.** `routeBody` responde a
   `GET /api/instruments/:id/technical-analysis` con el shape real `unmeasured`
   y sus `gaps`; elimina el fallback `{ data: [] }` que rompía el render mock de
   Mercado/DECISIÓN.
4. **Timeout alineado sin tocar el global.** `dia-d-auto-run.test.tsx` declara
   `TEST_TIMEOUT = 15_000` por test para cubrir sus esperas `SLOW_CI` (10 s);
   cinco repeticiones bajo carga CPU: `0` fallos.
5. **Test Python aislado de red.** `test_sync_subscribed_runs_only_ready_catalog_lists`
   parchea `default_constituent_provider()` con un stub async determinista
   (IBEX35/SPX listos, resto `None`); diez repeticiones: `0` fallos.
6. **Bump y expediente.** Package `2.11.253-beta` → `2.11.254-beta`; scripts
   DÍA-D con `meta.bump`/`_BUMP` alineados; pin PAPER re-anclado al árbol del
   sello; entrega y notas enlazadas abajo.

## Validación local

Ver [`validacion-sello.md`](./validacion-sello.md):

- Python: `ruff` **All checks passed**; `lint-imports` **4/4 KEPT**; `mypy`
  **679 ficheros**; `pytest` **4121 passed in 228.22s**.
- Web: `typecheck`/`lint` exit 0; suite **428 archivos / 3244 tests passed**;
  `contract:check` **OK**; `build` OK.
- Playwright mock afectado: **11 passed** (`gp-s5-rediseno-s1-s4`) y **4 passed**
  (`gp-e2e-mercado-dia-d-access-feedback-mock`).
- Manifiesto: [`02-cierre-hashes.sha256.txt`](./02-cierre-hashes.sha256.txt),
  **0 discrepancias** contra el árbol sellado.

## Límites declarados

- No cambia cálculos ni ADR-058/059; `Δ motor = 0` y `Δ decisión = 0`.
- Aprendizaje generalizable, mejora progresiva de la tasa y optimización por
  activo/régimen: **no demostrados**.
- ACS, BBVA, SAN e ITX siguen **REFUTED**.
- Alembic head `086_analysis_profile_versions`; sin migraciones aplicadas
  sobre `bolsa_v1` en este ciclo.

## Release tag CI

El certificador remoto es el Release tag CI de `v2.88.254-beta` sobre su SHA
exacto. Hasta que terminen en `success` `frontend`, `playwright (mock E2E)`,
`python` y el agregado `certify`, el sello **no se declara certificado** por CI
de tag. El tag `v2.88.253-beta` no se mueve y sigue **NO CERTIFICADO**
([`../v2.88.253/release-tag-ci-rojo.md`](../v2.88.253/release-tag-ci-rojo.md)).

## Invariantes

- **DINERO VIRTUAL.** `activationAllowed=false`. AUTO/PAPER **OFF**.
- Worker DÍA-D **OFF** por defecto de producto.
- PR #133 no fusionada. `main` = `04796120` / `v2.88.247-beta`.
- Tags `.253`, `.252`, `.251` y `.250` inmóviles.

## Refs

- [Entrega auditoría](../../entrega-auditoria-externa-v2.88.254-beta-2026-12-25.md)
- [Notas de release](../../release-notes-v2.88.254-beta.md)
- [Validación del sello](./validacion-sello.md)
- [Manifiesto SHA-256](./02-cierre-hashes.sha256.txt)
- [CHANGELOG](../../../../CHANGELOG.md)

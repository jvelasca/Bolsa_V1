## Objeto

Package `2.11.258-beta`. Tag anotado `v2.88.258-beta` sobre
`feat/adr-059-2-demo-empirica`.

Sello de corrección de manifiesto posterior a `v2.88.257-beta` (tag inmóvil
`12a54099`, Release tag CI verde run 52303223136 attempt 2). `.257` no se mueve:
su CI quedó verde, pero su manifiesto SHA-256 tenía 1 discrepancia en
`apps/api-python/scripts/v2_103_reenvio_settlements_politica.py` (hash
calculado sobre la copia local con CRLF; el blob versionado usa LF por
`.gitattributes`). `.258` recalcula el manifiesto sobre los blobs versionados
(**0 discrepancias** en el árbol del tag) sin cambios funcionales.

Tags históricos inmóviles:

- `v2.88.257-beta` → `12a54099` (Release tag CI verde; manifiesto corregido
  por `.258`).
- `v2.88.256-beta` → `3de8e7c7` (publicado, **NO CERTIFICADO** por su Release
  tag CI rojo, run 52294779621).
- `v2.88.255-beta` → `8b64d155` (último tag previo certificado por CI antes de
  `.257`).
- `v2.88.254-beta` → `6da6897e`; `v2.88.253-beta` → `95d531bc` →
  `5febe911` (**NO CERTIFICADO**); `v2.88.252-beta` → `c85ff9a1`;
  `v2.88.251-beta` / `v2.88.250-beta` **NO CERTIFICABLE**.

**DINERO VIRTUAL.** `activationAllowed=false`. AUTO/PAPER **OFF**. Worker DÍA-D
**OFF** por defecto de producto. Alembic head `088_profile_rollbacks`; sin
migraciones aplicadas sobre `bolsa_v1` en este ciclo.

Este sello **no** es una certificación independiente. No había clave GPG/SSH
configurada: el tag es anotado sin firma criptográfica.

## Checkout

```bash
git clone https://github.com/jvelasca/Bolsa_V1.git
cd Bolsa_V1
git fetch --tags
git checkout v2.88.258-beta
```

Un clon por defecto entrega `main`, que sigue en `.247`. El objeto de auditoría
es el **tag** `v2.88.258-beta`.

Punto de entrada:
[`docs/engineering/entrega-auditoria-externa-v2.88.258-beta-2026-12-28.md`](https://github.com/jvelasca/Bolsa_V1/blob/v2.88.258-beta/docs/engineering/entrega-auditoria-externa-v2.88.258-beta-2026-12-28.md)

## Qué corrige respecto a `.257`

1. **Manifiesto SHA-256.** Hashes calculados sobre los blobs versionados; el
   tag `v2.88.258-beta` verifica **0 discrepancias** con
   [`02-cierre-hashes.sha256.txt`](./evidence/v2.88.258/02-cierre-hashes.sha256.txt).
2. **Sin cambios funcionales.** Se conservan el narrowing de `profile` en
   `veto()` de `technical_analysis_service.py` (Mypy), las guardias de head
   Alembic `086_analysis_profile_versions` → `088_profile_rollbacks` en las
   pruebas PG, el nuevo test
   `test_veto_without_active_profile_fails_closed` y la revalidación de
   estados ADR-058.
3. **Bump y pin.** Package `2.11.257-beta` → `2.11.258-beta`, literales DÍA-D
   alineados y pin PAPER re-anclado al árbol del sello.

## Validación local

- Python: Ruff completo **All checks passed!**; `lint-imports` **4/4 KEPT**;
  Mypy **682 ficheros success**; regresión ADR-058 + ADR-059.2 **71 passed**;
  guardia de bump **3 passed**; verificador read-only **7 PASS / 0 PARTIAL /
  0 FAIL**.
- Web: `contract:check` OK; `pnpm window:test` **86 pass / 0 fail**.
- Manifiesto SHA-256 verificado contra el árbol del tag: **0 discrepancias**.
- PostgreSQL real y los bloques PG completos quedan como autoridad del Release
  tag CI.

## Release tag CI

El certificador remoto es el **Release tag CI de `v2.88.258-beta` sobre su SHA
exacto**: run [52309333159](https://github.com/jvelasca/Bolsa_V1/actions/runs/52309333159),
**VERDE**, con los 12 jobs requeridos en `success` y `certify` en `success`
(artifact `release-tag-ci-summary`, `status: GREEN` sobre `b22dd457`). La
certificación quedó archivada en
[`evidence/v2.88.258/certificacion-ci-verde.md`](./evidence/v2.88.258/certificacion-ci-verde.md)
en un commit posterior solo de documentación, sin mover el tag ni el
manifiesto.

## Límites declarados

- No se modifica la decisión científica: prerregistro **NO AUTORIZADO**,
  **0 hipótesis selladas o autorizadas**, hold-out **CERRADO**,
  `improvementDemonstrated=false`, `activationAllowed=false`.
- Premisas ADR-058: autoaprendizaje tras cada análisis y cobertura real del
  fundamental PIT siguen en **PARCIAL** (solo diagnóstico; contrato y guard PIT
  sin acreditación de cobertura integral).
- No sustituye una auditoría independiente del SHA, ficheros y ejecuciones.
- No aplica migraciones sobre `bolsa_v1`; no autoriza operativa real, AUTO,
  PAPER o LIVE.

## Evidencia

- [`evidence/v2.88.258/README.md`](./evidence/v2.88.258/README.md)
- [`evidence/v2.88.258/validacion-sello.md`](./evidence/v2.88.258/validacion-sello.md)
- [`evidence/v2.88.258/anexo-post-tag-2026-12-28.md`](./evidence/v2.88.258/anexo-post-tag-2026-12-28.md) — anexo documental posterior al tag (no forma parte de su árbol): cobertura del manifiesto, pin PAPER y resultado flaky del E2E AUTO diario
- [`evidence/v2.88.258/02-cierre-hashes.sha256.txt`](./evidence/v2.88.258/02-cierre-hashes.sha256.txt)
- [`entrega-auditoria-externa-v2.88.258-beta-2026-12-28.md`](./entrega-auditoria-externa-v2.88.258-beta-2026-12-28.md)
- [`evidence/v2.88.257/certificacion-ci-verde.md`](./evidence/v2.88.257/certificacion-ci-verde.md)

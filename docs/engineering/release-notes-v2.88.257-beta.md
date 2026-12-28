## Objeto

Package `2.11.257-beta`. Tag anotado `v2.88.257-beta` sobre
`feat/adr-059-2-demo-empirica`.

Sello correctivo posterior a `v2.88.256-beta` (tag inmóvil `3de8e7c7`,
publicado pero **NO CERTIFICADO** por su Release tag CI rojo, run
52294779621). `.256` no se mueve ni se recalifica retroactivamente:
`v2.88.255-beta` (`8b64d155`) sigue siendo el último tag certificado por CI.

No fusiona PR abiertas y no mueve `main` (`04796120`, tag `v2.88.247-beta`).

Tags históricos inmóviles:

- `v2.88.256-beta` → `3de8e7c7` (publicado, **NO CERTIFICADO** por CI de tag).
- `v2.88.255-beta` → `8b64d155` (último tag previo certificado por CI).
- `v2.88.254-beta` → `6da6897e` (inmóvil).
- `v2.88.253-beta` → `95d531bc` → `5febe911` (**NO CERTIFICADO**).
- `v2.88.252-beta` → `c85ff9a1` (inmóvil).
- `v2.88.251-beta` → `a824b15e` y `v2.88.250-beta` → `444760fa` (inmóviles,
  **NO CERTIFICABLE**).

**DINERO VIRTUAL.** `activationAllowed=false`. AUTO/PAPER **OFF**. Worker DÍA-D
**OFF** por defecto de producto. Alembic head
`088_analysis_profile_rollbacks`; sin migraciones aplicadas sobre `bolsa_v1` en
este ciclo.

Este sello **no** es una certificación independiente. El commit no está firmado
criptográficamente (el tag es anotado; se intenta firma si hay clave
configurada y se declara el resultado en el expediente).

## Checkout

```bash
git clone https://github.com/jvelasca/Bolsa_V1.git
cd Bolsa_V1
git fetch --tags
git checkout v2.88.257-beta
```

Un clon por defecto entrega `main`, que sigue en `.247`. El objeto de auditoría
es el **tag** `v2.88.257-beta`.

Punto de entrada:
[`docs/engineering/entrega-auditoria-externa-v2.88.257-beta-2026-12-28.md`](https://github.com/jvelasca/Bolsa_V1/blob/v2.88.257-beta/docs/engineering/entrega-auditoria-externa-v2.88.257-beta-2026-12-28.md)

Diff de referencia: `v2.88.256-beta` → `v2.88.257-beta`.

## Qué corrige respecto a `.256`

1. **Mypy (job `python`).** En `veto()` de
   `packages/py/application/src/bolsa_application/technical_analysis_service.py`
   se añade narrowing explícito de `profile`: si no hay versión activa se lanza
   `ValueError` antes de `str(profile.id)`, tanto en la rama de experimento
   como en la de propuesta (comprobación de perfil activo antes de
   `parent_version_id`). Sin supresiones `type: ignore` y sin cambio de
   comportamiento más allá del fail-closed explícito.
2. **Guardias de head Alembic (job `lifecycle-pg`).** Actualizadas de
   `086_analysis_profile_versions` a `088_analysis_profile_rollbacks` en las
   pruebas PG, conservando los roundtrip `upgrade`/`downgrade` y las
   aserciones de head. Se incluyen los dos archivos que no llegaron a
   ejecutarse en el tag CI (`test_auto_p7_lease_claim_pg.py`,
   `test_account_evidence_policy_pg.py`). No se tocan las pruebas que derivan
   la head dinámicamente.
3. **Cobertura y revalidación.** Nuevo test
   `test_veto_without_active_profile_fails_closed`. Regresión ADR-058
   ejecutada: `threshold_held`, `threshold_pierced`, `invalidated`,
   `inconclusive`, invalidación direccional alcista/bajista, misma vela/hora y
   huecos semanales. Verificador read-only `tools/adr059_2_reaudit.py`:
   **7 PASS / 0 PARTIAL / 0 FAIL**. Mypy local sobre el objetivo del CI:
   **682 ficheros, sin errores**. Ruff limpio e `import-linter` **4/4 KEPT**.
4. **Bump y pin.** Package `2.11.256-beta` → `2.11.257-beta`, literales
   `meta.bump`/`_BUMP` de scripts DÍA-D alineados y pin PAPER re-anclado al
   árbol del sello.

## Validación local

- Python: Ruff completo **All checks passed!**; `lint-imports` **4/4 KEPT**;
  Mypy **682 ficheros success**; regresión ADR-058 + ADR-059.2 **71 passed**;
  guardia de bump **3 passed**; verificador read-only **7 PASS / 0 PARTIAL /
  0 FAIL**.
- Web: `contract:check` OK.
- `pnpm window:test`: **86 pass / 0 fail**.
- Manifiesto SHA-256: **0 discrepancias** con
  [`02-cierre-hashes.sha256.txt`](./evidence/v2.88.257/02-cierre-hashes.sha256.txt).
- PostgreSQL real y los bloques PG completos quedan como autoridad del Release
  tag CI (en local no hay PG disponible).

## Release tag CI

El certificador remoto es el **Release tag CI de `v2.88.257-beta` sobre su SHA
exacto**. Hasta que ese workflow termine en verde, este sello **no se declara
certificado por CI de tag**. Si termina en verde, su certificación se archivará
en un commit posterior solo de documentación, sin mover el tag ni el
manifiesto. Si algún job falla, la corrección se publicará con un commit y tag
nuevos, sin reescribir el tag publicado.

## Límites declarados

- No se modifica la decisión científica: prerregistro **NO AUTORIZADO**,
  **0 hipótesis selladas o autorizadas**, hold-out **CERRADO**,
  `improvementDemonstrated=false`, `activationAllowed=false`.
- Premisas ADR-058: dirección única, estados, promoción supervisada, separación
  veracidad/rentabilidad, indicadores/pivots y cobertura funcional **PASS**;
  autoaprendizaje tras cada análisis y cobertura real del fundamental PIT
  siguen en **PARCIAL** (solo diagnóstico; contrato y guard PIT sin
  acreditación de cobertura integral).
- No sustituye una auditoría independiente del SHA, ficheros y ejecuciones.
- No aplica migraciones sobre `bolsa_v1`.
- No autoriza operativa real, AUTO, PAPER o LIVE.

## Evidencia

- [`evidence/v2.88.257/README.md`](./evidence/v2.88.257/README.md)
- [`evidence/v2.88.257/validacion-sello.md`](./evidence/v2.88.257/validacion-sello.md)
- [`evidence/v2.88.257/02-cierre-hashes.sha256.txt`](./evidence/v2.88.257/02-cierre-hashes.sha256.txt)
- [`entrega-auditoria-externa-v2.88.257-beta-2026-12-28.md`](./entrega-auditoria-externa-v2.88.257-beta-2026-12-28.md)
- [`evidence/v2.88.256/release-tag-ci-rojo.md`](./evidence/v2.88.256/release-tag-ci-rojo.md) — observación del rojo de `.256`

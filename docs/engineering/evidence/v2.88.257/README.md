# Expediente de sello — `v2.88.257-beta` / package `2.11.257-beta`

**Fecha:** 2026-12-28

**Objeto:** sello correctivo posterior a `v2.88.256-beta` (tag inmóvil
`3de8e7c71f75248fe56b753985502a3b52e41616`, publicado pero **NO CERTIFICADO**
por su Release tag CI rojo, run 52294779621). Remedia las dos causas del rojo y
revalida los estados ADR-058, sin tocar `.256`.

- **No se mueve `main`** (`04796120`, tag `v2.88.247-beta`).
- **No se fusionan PR abiertas.**
- **No se mueve ningún tag histórico**; `.255` (`8b64d155`) sigue siendo el
  último tag certificado por CI y `.256` permanece **NO CERTIFICADO**.
- La decisión científica **no cambia**: prerregistro **NO AUTORIZADO**,
  **0 hipótesis selladas o autorizadas**, hold-out **CERRADO**,
  `improvementDemonstrated=false`, `activationAllowed=false`.

## Identidad

| Verdad | Valor |
| --- | --- |
| Producto / tag | `v2.88.257-beta` |
| Package | `2.11.257-beta` (`package.json`) |
| Bump | `2.11.256-beta` → `2.11.257-beta` (también `meta.bump`/`_BUMP` de scripts DÍA-D) |
| Rama | `feat/adr-059-2-demo-empirica` |
| Base inmóvil | `v2.88.256-beta` → `3de8e7c7` (publicado, **NO CERTIFICADO** por CI de tag) |
| Último tag certificado | `v2.88.255-beta` → `8b64d155` |
| `main` | `04796120` / `v2.88.247-beta` (sin cambios) |
| Alembic head | `088_analysis_profile_rollbacks` |
| Migraciones aplicadas sobre `bolsa_v1` | Ninguna en este ciclo |

## Qué publica

1. **Mypy en `veto()`.** Narrowing explícito de `profile` en
   `packages/py/application/src/bolsa_application/technical_analysis_service.py`:
   si no hay versión activa se lanza `ValueError` antes de `str(profile.id)`;
   la rama de propuesta comprueba el perfil activo antes de
   `parent_version_id`. Sin supresiones `type: ignore` y sin silenciar el
   defecto.
2. **Guardias de head Alembic.** `086_analysis_profile_versions` →
   `088_analysis_profile_rollbacks` en las pruebas PG, incluidos mensajes y
   docstrings, conservando los roundtrip `upgrade`/`downgrade` y la aserción de
   head. Se corrigen también los dos archivos que no llegaron a ejecutarse en
   el tag CI (`test_auto_p7_lease_claim_pg.py`,
   `test_account_evidence_policy_pg.py`).
3. **Cobertura y revalidación.** Nuevo test
   `test_veto_without_active_profile_fails_closed` en
   `packages/py/application/tests/test_technical_analysis_profile_versions.py`;
   regresión ADR-058 (`threshold_held`, `threshold_pierced`, `invalidated`,
   `inconclusive`, invalidación direccional) y ADR-059.2 ejecutada.
4. **Bump y expediente.** Package y literales DÍA-D alineados; pin PAPER
   re-anclado al árbol del sello mediante `scripts/window-pin.mjs --write`.

## Validación local

El detalle de comandos y resultados medidos está en
[`validacion-sello.md`](./validacion-sello.md). Resumen:

- Ruff completo: **All checks passed!**
- Import-linter: **4 contratos KEPT / 0 broken**.
- Mypy (objetivo del CI): **Success: no issues found in 682 source files**.
- Regresión ADR-058 + ADR-059.2: **71 passed**.
- Guardia de bump DÍA-D: **3 passed**.
- Verificador read-only `tools/adr059_2_reaudit.py`: **7 PASS / 0 PARTIAL /
  0 FAIL**.
- Web `contract:check`: **OK**.
- `pnpm window:test`: **86 pass / 0 fail**.
- Manifiesto SHA-256 del sello: **0 discrepancias** con
  [`02-cierre-hashes.sha256.txt`](./02-cierre-hashes.sha256.txt).

## Invariantes y límites declarados

- **DINERO VIRTUAL.** `activationAllowed=false`; AUTO/PAPER **OFF**; worker
  DÍA-D **OFF** por defecto de producto.
- **Gobernanza ADR-059.2 sin cambios:** `improvementDemonstrated=false`,
  0 hipótesis confirmadas, 0 hipótesis selladas, 0 hipótesis autorizadas para
  prerregistro, hold-out **CERRADO**. El autoaprendizaje permanece en modo
  diagnóstico; no se abre prerregistro ni se promueve nada.
- **Premisas ADR-058:** dirección única, estados, promoción supervisada,
  separación veracidad/rentabilidad, indicadores/pivots y cobertura funcional
  **PASS**; autoaprendizaje tras cada análisis (sin simulación universal ni
  mejora empírica demostrada) y cobertura real del fundamental PIT (contrato y
  guard existen, cobertura integral no acreditada) siguen en **PARCIAL**.
- El sello **no** aplica migraciones sobre `bolsa_v1` ni modifica el ledger
  vivo.
- El sello **no** es una certificación independiente. El tag es anotado; se
  intenta firma si hay clave configurada y el resultado se declara en la
  certificación archivada. El certificador remoto es el Release tag CI de
  `v2.88.257-beta` sobre su SHA exacto; si termina en verde, su certificación
  se archivará en un commit posterior solo de documentación sin mover el tag ni
  el manifiesto.
- No autoriza operativa real, AUTO, PAPER o LIVE.

## Documentos del sello

- [`validacion-sello.md`](./validacion-sello.md) — comandos y resultados locales.
- [`02-cierre-hashes.sha256.txt`](./02-cierre-hashes.sha256.txt) — manifiesto
  SHA-256 del sello.
- [`release-notes-v2.88.257-beta.md`](../../release-notes-v2.88.257-beta.md) —
  notas de la pre-release.
- [`entrega-auditoria-externa-v2.88.257-beta-2026-12-28.md`](../../entrega-auditoria-externa-v2.88.257-beta-2026-12-28.md) —
  punto de entrada para reauditoría externa desde GitHub.
- [`../v2.88.256/release-tag-ci-rojo.md`](../v2.88.256/release-tag-ci-rojo.md) —
  observación del rojo de `.256`.

# Expediente de sello — `v2.88.258-beta` / package `2.11.258-beta`

**Fecha:** 2026-12-28

**Objeto:** sello de corrección de manifiesto posterior a `v2.88.257-beta`
(tag inmóvil `12a54099581badc7326534c8bf857b589487baca`, Release tag CI verde
run 52303223136 attempt 2). Corrige la única discrepancia del manifiesto de
`.257` (CRLF local frente a blob LF en
`apps/api-python/scripts/v2_103_reenvio_settlements_politica.py`) y conserva
íntegras las correcciones funcionales de CI de `.257`.

- **No se mueve `main`** (`04796120`, tag `v2.88.247-beta`).
- **No se fusionan PR abiertas.**
- **No se mueve ningún tag histórico**: `.257` conserva su CI verde y su
  árbol; `.256` (`3de8e7c7`) sigue publicado pero **NO CERTIFICADO** por su
  Release tag CI rojo; `.255` (`8b64d155`) permaneció como último tag previo
  certificado antes de `.257`.
- La decisión científica **no cambia**: prerregistro **NO AUTORIZADO**,
  **0 hipótesis selladas o autorizadas**, hold-out **CERRADO**,
  `improvementDemonstrated=false`, `activationAllowed=false`.

## Identidad

| Verdad | Valor |
| --- | --- |
| Producto / tag | `v2.88.258-beta` |
| Package | `2.11.258-beta` (`package.json`) |
| Bump | `2.11.257-beta` → `2.11.258-beta` (también `meta.bump`/`_BUMP` de scripts DÍA-D) |
| Rama | `feat/adr-059-2-demo-empirica` |
| Tag | `v2.88.258-beta` (anotado sin firma criptográfica: no había clave GPG/SSH) → `b22dd457` |
| Release tag CI | **VERDE** — run [52309333159](https://github.com/jvelasca/Bolsa_V1/actions/runs/52309333159), `certify` en `success` |
| Base inmóvil | `v2.88.257-beta` → `12a54099` (Release tag CI verde; manifiesto corregido por `.258`) |
| `main` | `04796120` / `v2.88.247-beta` (sin cambios) |
| Alembic head | `088_profile_rollbacks` |
| Migraciones aplicadas sobre `bolsa_v1` | Ninguna en este ciclo |

## Qué publica

1. **Manifiesto SHA-256 correcto.** El manifiesto
   [`02-cierre-hashes.sha256.txt`](./02-cierre-hashes.sha256.txt) se calcula
   sobre los blobs versionados (no sobre la copia local) y verifica
   **0 discrepancias** contra el árbol del tag `v2.88.258-beta`, incluido
   `apps/api-python/scripts/v2_103_reenvio_settlements_politica.py`.
2. **Sin cambios funcionales respecto a `.257`.** Se conservan el narrowing
   explícito de `profile` en `veto()` de `technical_analysis_service.py`
   (Mypy), las guardias de head Alembic
   `086_analysis_profile_versions` → `088_profile_rollbacks` en pruebas PG, el
   test `test_veto_without_active_profile_fails_closed` y la revalidación
   ADR-058/ADR-059.2 (`threshold_held`, `threshold_pierced`, `invalidated`,
   `inconclusive`, invalidación direccional).
3. **Bump y expediente.** Package y literales DÍA-D alineados (`2.11.258-beta`);
   pin PAPER re-anclado al árbol del sello mediante
   `scripts/window-pin.mjs --write`.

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
- Web `contract:check`: **OK**; `pnpm window:test`: **86 pass / 0 fail**.
- Manifiesto SHA-256 verificado contra el árbol del tag: **0 discrepancias**.

## Invariantes y límites declarados

- **DINERO VIRTUAL.** `activationAllowed=false`; AUTO/PAPER **OFF**; worker
  DÍA-D **OFF** por defecto de producto.
- **Gobernanza ADR-059.2 sin cambios:** `improvementDemonstrated=false`,
  0 hipótesis confirmadas, 0 hipótesis selladas, 0 hipótesis autorizadas para
  prerregistro, hold-out **CERRADO**. Autoaprendizaje solo en modo diagnóstico;
  no se abre prerregistro ni se promueve nada.
- **Premisas ADR-058:** dirección única, estados, promoción supervisada,
  separación veracidad/rentabilidad, indicadores/pivots y cobertura funcional
  **PASS**; autoaprendizaje tras cada análisis y cobertura real del fundamental
  PIT siguen en **PARCIAL** (solo diagnóstico; contrato y guard PIT sin
  acreditación de cobertura integral).
- El sello **no** aplica migraciones sobre `bolsa_v1` ni modifica el ledger
  vivo.
- El sello **no** es una certificación independiente. No había clave GPG/SSH
  configurada, por lo que el tag es anotado sin firma criptográfica. El
  certificador remoto es el Release tag CI de `v2.88.258-beta` sobre su SHA
  exacto; terminó **VERDE** (run 52309333159) y su certificación se archivó en
  [`certificacion-ci-verde.md`](./certificacion-ci-verde.md), en un commit
  posterior solo de documentación sin mover el tag ni el manifiesto.
- No autoriza operativa real, AUTO, PAPER o LIVE.

## Documentos del sello

- [`validacion-sello.md`](./validacion-sello.md) — comandos y resultados locales.
- [`certificacion-ci-verde.md`](./certificacion-ci-verde.md) — Release tag CI
  verde del tag `v2.88.258-beta` (run 52309333159) y artifact de certificación.
- [`anexo-post-tag-2026-12-28.md`](./anexo-post-tag-2026-12-28.md) — anexo
  documental posterior al tag (no forma parte de su árbol): cobertura del
  manifiesto sobre `scripts/lib/window-forward.mjs`, pin PAPER y resultado
  flaky del job `playwright (live AUTO daily chain)`.
- [`02-cierre-hashes.sha256.txt`](./02-cierre-hashes.sha256.txt) — manifiesto
  SHA-256 del sello.
- [`release-notes-v2.88.258-beta.md`](../../release-notes-v2.88.258-beta.md) —
  notas de la pre-release.
- [`entrega-auditoria-externa-v2.88.258-beta-2026-12-28.md`](../../entrega-auditoria-externa-v2.88.258-beta-2026-12-28.md) —
  punto de entrada para reauditoría externa desde GitHub.
- [`../v2.88.257/certificacion-ci-verde.md`](../v2.88.257/certificacion-ci-verde.md) —
  certificación CI verde de `.257` y hallazgo de manifiesto corregido aquí.
- [`../v2.88.256/release-tag-ci-rojo.md`](../v2.88.256/release-tag-ci-rojo.md) —
  observación del rojo de `.256`.
